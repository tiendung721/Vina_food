from scripts.build_pad_live import build


def test_live_flow_publishes_complete_files_and_has_no_test_download_actions(config, tmp_path):
    out = build(config, tmp_path / 'live.robin.txt')
    flow = out.read_text(encoding='utf-8')
    assert 'LOOP LiveRound FROM 1 TO 1000000000 STEP 1' in flow
    assert "IF GroupCheck <> $'''OK''' THEN" in flow
    assert 'Variables.ConvertJsonToCustomObject Json: LiveJson' in flow
    assert 'File.Move Files: PendingPath Destination: SpoolFolder' in flow
    assert flow.index('File.WriteText File: PendingPath') < flow.index('File.Move Files: PendingPath')
    assert 'Test finished' not in flow
    assert 'SendKeys' not in flow
    assert 'PHOTO_CLICK_REQUESTED' not in flow
    assert config.token not in flow
    assert 'RunPowerShellScript' not in flow
    # Index quotes escaped inside an interpolated PAD string are rejected by LangParser.
    assert "%LiveResult[\\'" not in flow
    assert '%LiveResult.code%' in flow
    assert '%LiveResult.file_name%' in flow


def test_live_flow_uses_native_core_group_validation_and_exports_scripts(config, tmp_path):
    out = build(config, tmp_path / 'live.robin.txt')
    check = (out.parent / 'GroupCheck_LIVE.js').read_text(encoding='utf-8')
    assert 'group_validate()' in check
    assert 'r.top > 85' not in check
    assert 'LiveCycle_LIVE.js' in {path.name for path in out.parent.iterdir()}
    cycle = (out.parent / 'LiveCycle_LIVE.js').read_text(encoding='utf-8')
    assert 'createLiveBridge(document, window, config).cycle()' in cycle
