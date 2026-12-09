from scripts.build_pad_managed import build


def test_common_flow_uses_runtime_script_and_preserves_active_command(config,tmp_path):
    path=config.root/'data/pad_runtime/current.js';path.parent.mkdir(parents=True)
    path.write_text('active-command',encoding='utf-8')
    output=build(config,tmp_path/'common.robin.txt');text=output.read_text(encoding='utf-8')
    assert path.read_text(encoding='utf-8')=='active-command'
    assert 'Javascript: JsSource' in text
    assert 'const config' not in text and config.group_name not in text and config.group_id not in text
    assert 'pending' in text and 'File.Move Files:' in text
    assert config.token not in text
