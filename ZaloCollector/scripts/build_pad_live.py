"""Build a native PAD flow that publishes text snapshots for the Windows Agent.

No PowerShell actions or secrets are embedded in the generated flow.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collector_windows.agent.config import load


def literal(text):
    escaped = str(text).replace('\\', '\\\\').replace('"', '\\"').replace("'", "\\'")
    return "$'''" + escaped + "'''"


def build(config, output):
    source_folder = ROOT / 'collector_windows/javascript'
    core = (source_folder / 'core.js').read_text(encoding='utf-8')
    live = (source_folder / 'live_bridge.js').read_text(encoding='utf-8')
    selectors = json.loads((source_folder / 'selectors.json').read_text(encoding='utf-8-sig'))
    context = {name: getattr(config, name) for name in (
        'collector_id', 'group_id', 'group_name', 'history_target', 'history_max_scrolls', 'poll_seconds')}
    context.update(selectors=selectors, click_delay_ms=2500)
    prelude = core + '\nconst config = ' + json.dumps(context, ensure_ascii=False) + ';\n'

    def script(body, bridge=False):
        return 'function ExecuteScript() {\n' + prelude + (live + '\n' if bridge else '') + body + '\n}'

    scripts = {
        'GroupOpenStatus': script('''const api = createCollector(document, window, config);
if (api.group_validate().ok) return "ALREADY_OPEN";
const result = api.group_search();
window.__pwsNavLive = {code: result.code, reason: result.reason || null};
return result.code;'''),
        'GroupCheck': script('''const result = createCollector(document, window, config).group_validate();
return result.ok ? "OK" : result.code;'''),
        'LiveInit': script('return JSON.stringify(createLiveBridge(document, window, config).init());', True),
        'LiveCycle': script('return JSON.stringify(createLiveBridge(document, window, config).cycle());', True),
    }

    def js(name, result, indent=''):
        return indent + 'WebAutomation.ExecuteJavascript BrowserInstance: Browser Javascript: ' + literal(scripts[name]) + ' Result=> ' + result

    def message(text, indent=''):
        return indent + 'Display.ShowMessageDialog.ShowMessage Icon: Display.Icon.ErrorIcon Buttons: Display.Buttons.OK DefaultButton: Display.DefaultButton.Button1 IsTopMost: True Message: ' + literal(text) + ' Title: ' + literal('PWS Dashboard - STOP') + ' ButtonPressed=> StopButton'

    def health(indent=''):
        return [
            indent + 'File.WriteText File: ' + literal(r'%PendingFolder%\collector_health.json') + " TextToWrite: LiveResult['health_json'] AppendNewLine: False IfFileExists: File.IfFileExists.Overwrite Encoding: File.FileEncoding.UTF8NoBOM",
            indent + 'File.Move Files: ' + literal(r'%PendingFolder%\collector_health.json') + ' Destination: DataFolder IfFileExists: File.IfExists.Overwrite MovedFiles=> MovedHealth',
        ]

    lines = ['SET RootFolder TO ' + literal(config.root),
             'SET DataFolder TO ' + literal(r'%RootFolder%\data'),
             'SET PendingFolder TO ' + literal(r'%DataFolder%\pad_publish'),
             'SET SpoolFolder TO ' + literal(r'%DataFolder%\spool')]
    for variable, parent, name in [('DataFolder', 'RootFolder', 'data'), ('PendingFolder', 'DataFolder', 'pad_publish'), ('SpoolFolder', 'DataFolder', 'spool')]:
        lines += [f'IF (Folder.IfFolderExists.DoesNotExist Path: {variable}) THEN',
                  '    Folder.Create FolderPath: ' + parent + ' FolderName: ' + literal(name) + ' Folder=> CreatedFolder', 'END']
    desktop = {'DisplayName': 'Local computer', 'Route': {'ServerType': 'Local', 'ServerAddress': ''}, 'DesktopType': 'local'}
    lines += ['WebAutomation.LaunchChrome.AttachToChromeByUrl TargetDesktop: ' + literal(json.dumps(desktop, separators=(',', ':'))) + ' CommunicationMode: WebAutomation.BrowserCommunicationMethod.Extension TabUrl: ' + literal(config.zalo_url) + ' AttachTimeout: 10 MatchMode: WebAutomation.MatchMode.Partial BrowserInstance=> Browser',
              'WAIT 2', 'SET GroupCheck TO ' + literal('NOT_CHECKED'),
              'LOOP GroupAttempt FROM 1 TO 15 STEP 1', js('GroupOpenStatus', 'GroupOpenStatus', '    '),
              '    WAIT 3', js('GroupCheck', 'GroupCheck', '    ')]
    for variable, value in [('GroupCheck', 'OK'), ('GroupOpenStatus', 'GROUP_AMBIGUOUS'), ('GroupOpenStatus', 'ORIGIN_NOT_ALLOWED'), ('GroupOpenStatus', 'SELECTORS_UNVERIFIED')]:
        lines += ['    IF ' + variable + ' = ' + literal(value) + ' THEN', '        EXIT LOOP', '    END']
    lines += ['END', 'IF GroupCheck <> ' + literal('OK') + ' THEN',
              message('Chưa mở được đúng nhóm. GroupOpenStatus=%GroupOpenStatus%; GroupCheck=%GroupCheck%', '    '),
              '    EXIT Code: 1', 'END', js('LiveInit', 'LiveJson'),
              'Variables.ConvertJsonToCustomObject Json: LiveJson CustomObject=> LiveResult']
    lines += health()
    lines += ["IF LiveResult['ok'] = False THEN", message("%LiveResult.code%", '    '), '    EXIT Code: 2', 'END',
              'LOOP LiveRound FROM 1 TO 1000000000 STEP 1', js('LiveCycle', 'LiveJson', '    '),
              '    Variables.ConvertJsonToCustomObject Json: LiveJson CustomObject=> LiveResult']
    lines += health('    ')
    lines += ["    IF LiveResult['ok'] = False THEN", message("%LiveResult.code%", '        '), '        EXIT Code: 3', '    END',
              "    IF LiveResult['has_snapshot'] = True THEN",
              '        SET PendingPath TO ' + literal(r"%PendingFolder%\%LiveResult.file_name%"),
              "        File.WriteText File: PendingPath TextToWrite: LiveResult['snapshot_json'] AppendNewLine: False IfFileExists: File.IfFileExists.Overwrite Encoding: File.FileEncoding.UTF8NoBOM",
              '        File.Move Files: PendingPath Destination: SpoolFolder IfFileExists: File.IfExists.Overwrite MovedFiles=> PublishedFiles',
              '    END', "    WAIT LiveResult['delay_seconds']", 'END']
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    for name, content in scripts.items():
        (output.parent / (name + '_LIVE.js')).write_text(content, encoding='utf-8')
    (output.parent / 'live-config.json').write_text(json.dumps(context, ensure_ascii=False), encoding='utf-8')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/exports/pad_group_fix/PWS_DASHBOARD_LIVE.robin.txt')
    args = parser.parse_args()
    print('Created: ' + str(build(load(args.config), args.output)))


if __name__ == '__main__':
    main()
