"""Build ONE PAD transport flow. Group configuration and JS are read at runtime, not embedded."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from collector_windows.agent.config import load
from collector_windows.agent.runtime_io import atomic_text
from scripts.build_pad_live import literal


def build(config, output=None):
    output=Path(output) if output else config.root/'data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt'
    folder=config.root/'data/pad_runtime'
    folder.mkdir(parents=True,exist_ok=True)
    # Do not overwrite an Agent's current command when preparing/reinstalling the flow.
    if not (folder/'current.js').exists():
        from collector_windows.agent.runtime import IDLE
        atomic_text(folder/'current.js',IDLE)
    q=literal
    desktop={'DisplayName':'Local computer','Route':{'ServerType':'Local','ServerAddress':''},'DesktopType':'local'}
    lines=[
        'SET RootFolder TO '+q(config.root),
        'SET RuntimeFolder TO '+q(r'%RootFolder%\data\pad_runtime'),
        'File.ReadTextFromFile.ReadText File: '+q(r'%RuntimeFolder%\batch.id')+' Encoding: File.TextFileEncoding.UTF8 Content=> BatchId',
        'SET BrowserAttached TO False',
        # A bounded transport loop serves only the current scheduled round.
        'LOOP RuntimeRound FROM 1 TO '+str(config.pad_batch_timeout_seconds*4)+' STEP 1',
        '    BLOCK RecoverableTransport',
        '    ON BLOCK ERROR all',
        '        SET BrowserAttached TO False',
        '    END',
        '        IF BrowserAttached = False THEN',
        '            WebAutomation.LaunchChrome.AttachToChromeByUrl TargetDesktop: '+q(json.dumps(desktop,separators=(',',':')))+' CommunicationMode: WebAutomation.BrowserCommunicationMethod.Extension TabUrl: '+q(config.zalo_url)+' AttachTimeout: 10 MatchMode: WebAutomation.MatchMode.Partial BrowserInstance=> Browser',
        '            SET BrowserAttached TO True',
        '        END',
        '        File.ReadTextFromFile.ReadText File: '+q(r'%RuntimeFolder%\current.js')+' Encoding: File.TextFileEncoding.UTF8 Content=> JsSource',
        '        SET JsSource TO '+q('function ExecuteScript() { const padBatchId = "%BatchId%"; const run = (%JsSource%); return run(); }'),
        '        WebAutomation.ExecuteJavascript BrowserInstance: Browser Javascript: JsSource Result=> JsResult',
        '        IF JsResult <> '+q('')+' THEN',
        '            Variables.ConvertJsonToCustomObject Json: JsResult CustomObject=> Result',
        "            IF Result['job_id'] <> "+q('')+' THEN',
        '                File.WriteText File: '+q(r'%RuntimeFolder%\pending\result.json')+' TextToWrite: JsResult AppendNewLine: False IfFileExists: File.IfFileExists.Overwrite Encoding: File.FileEncoding.UTF8NoBOM',
        '                File.Move Files: '+q(r'%RuntimeFolder%\pending\result.json')+' Destination: RuntimeFolder IfFileExists: File.IfExists.Overwrite MovedFiles=> ResultFiles',
        '            END',
        "            IF Result['job_id'] = "+q('STOP')+' THEN',
        '                EXIT LOOP',
        '            END',
        '        END',
        '    END',
        '    WAIT 0.25',
        'END',
    ]
    (folder/'pending').mkdir(exist_ok=True)
    atomic_text(output,'\n'.join(lines)+'\n')
    return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config'); parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    print(build(load(args.config),args.output))
