# Dán flow PAD theo từng bước

Trạng thái: action text chưa được nghiệm thu trên PAD/Zalo thật. File để dán là Zalo_Text_Collector_NO_SCRIPTS.robin.txt. File này chưa có ba action PowerShell; nếu chạy ngay, flow dừng ở ADD_INIT_POWERSHELL_ACTION.

## 1. Dán các action thường

Trong PAD Designer, tạo flow mới và mở Main. Mở file Zalo_Text_Collector_NO_SCRIPTS.robin.txt bằng Notepad, copy toàn bộ nội dung, chuột phải vùng trống trong Main rồi chọn Paste. Nếu Main đã có action thử Set variable, xóa action thử hoặc dùng flow mới để tránh hai lần đặt RootFolder.

## Thứ tự cuối cùng trong Main

Các dòng thụt vào nằm bên trong Loop hoặc If. Chỉ thay ba action giữ chỗ được nêu; giữ nguyên thứ tự các action khác.

| Vị trí | Action trong Main | Cấu hình chính |
|---|---|---|
| 1 | Set variable | RootFolder = D:\Work\Project\Vinafood\ZaloCollector |
| 2 | Run PowerShell script (init) | Thay Set variable ControlJson đầu tiên; output ControlJson; timeout 60 giây |
| 3 | Convert JSON to custom object | JSON = ControlJson; output Control |
| 4 | If Control['continue'] = False | Bên trong: Exit flow, code 1; đổi ErrorMessage thành PAD_INIT_FAILED |
| 5 | Launch new Chrome | URL https://chat.zalo.me/; không xóa cookie/cache; output Browser |
| 6 | Wait | 3 giây |
| 7 | Loop | LoopIndex từ 1 đến 1000000000, bước 1 |
| 7.1 | If Control['continue'] = False | Bên trong: Exit loop |
| 7.2 | Read text from file | %RootFolder%\data\pad\current.js; UTF-8; output JsSource |
| 7.3 | Run JavaScript function on web page | Browser instance = Browser; JavaScript function = JsSource; output JsResult |
| 7.4 | If JsResult rỗng | Bên trong: Exit loop |
| 7.5 | Write text to file | %RootFolder%\data\pad\result.json; text = JsResult; UTF-8; overwrite; không thêm newline |
| 7.6 | Run PowerShell script (consume) | Thay Set variable ControlJson thứ hai; output ControlJson; timeout 60 giây |
| 7.7 | Convert JSON to custom object | JSON = ControlJson; output Control |
| 7.8 | If Control['continue'] = False | Bên trong: Exit loop |
| 7.9 | Wait | Control['delay_seconds'] giây |
| 8 | Run PowerShell script (stop) | Thay Set variable StopPlaceholder sau End của Loop |

Nếu chỉ thêm Run PowerShell script mà không xóa hai Set variable ControlJson giữ chỗ, giá trị từ script sẽ bị ghi đè và flow dừng.

## 2. Thêm action PowerShell cho init

Tìm action Set variable đặt ControlJson ngay sau RootFolder. Xóa action đó và thêm Run PowerShell script vào đúng vị trí, trước Convert JSON to custom object. Dán mã dưới đây vào trường PowerShell code. Ở phần Variables produced, đổi PowershellOutput thành ControlJson; giữ ScriptError mặc định. Bật Fail after timeout và đặt Timeout = 60 giây. Trong If ngay sau Convert JSON, đổi ErrorMessage của Exit từ ADD_INIT_POWERSHELL_ACTION thành PAD_INIT_FAILED.

~~~powershell
$env:PYTHONUTF8='1'
try {
    Set-Location -LiteralPath '%RootFolder%\collector_windows'
    $control = & '%RootFolder%\.venv\Scripts\python.exe' -m agent.pad init 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $control) { throw 'PAD_INIT_FAILED' }
    Write-Output $control
} catch {
    Write-Output '{"continue":false,"delay_seconds":0,"phase":"STOP"}'
}
~~~

## 3. Thêm action PowerShell cho consume

Trong vòng lặp, tìm action Set variable đặt ControlJson ngay sau Write text to file. Xóa action đó và thêm Run PowerShell script vào đúng vị trí, trước Convert JSON to custom object thứ hai. Ở phần Variables produced, đổi PowershellOutput thành ControlJson; giữ ScriptError mặc định. Bật Fail after timeout và đặt Timeout = 60 giây.

~~~powershell
$env:PYTHONUTF8='1'
try {
    Set-Location -LiteralPath '%RootFolder%\collector_windows'
    $control = & '%RootFolder%\.venv\Scripts\python.exe' -m agent.pad consume 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $control) { throw 'PAD_CONSUME_FAILED' }
    Write-Output $control
} catch {
    Write-Output '{"continue":false,"delay_seconds":0,"phase":"STOP"}'
}
~~~

## 4. Thêm action PowerShell cho stop

Sau End của vòng lặp, xóa action Set variable đặt StopPlaceholder. Thêm Run PowerShell script vào đúng vị trí. Output của action stop có thể giữ tên mặc định; đặt Timeout = 60 giây:

~~~powershell
$env:PYTHONUTF8='1'
Set-Location -LiteralPath '%RootFolder%\collector_windows'
& '%RootFolder%\.venv\Scripts\python.exe' -m agent.pad stop
~~~

Lưu flow. Chỉ chạy sau khi kiểm tra đủ ba action PowerShell, output ControlJson, Chrome extension/WebDriver và các selector trong collector_windows/javascript/selectors.json. Trong Designer, đặt xử lý lỗi cho Main để lỗi Chrome/JavaScript/file/PowerShell gọi bước stop trước khi kết thúc; xem PAD_SETUP.md. Selector hiện để verified=false, nên flow phải dừng an toàn trước khi đọc tin thật. Xem PAD_SETUP.md để khảo sát và xác minh selector.
