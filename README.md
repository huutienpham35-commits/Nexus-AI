# Nexus AI

Nexus AI là ứng dụng trợ lý AI desktop dành cho Windows, xây dựng bằng PySide6, Qt WebEngine và React. Ứng dụng hỗ trợ nhiều nhà cung cấp mô hình, hội thoại nền, tool call có bước duyệt, tìm kiếm web, thao tác tệp, lịch tác vụ, bộ nhớ người dùng và thông báo Windows.

## TÍNH NĂNG CHÍNH

- Giao diện desktop native kết hợp React, hỗ trợ nhiều giao diện và phông chữ.
- Quản lý nhiều cuộc trò chuyện, thư mục, ghim, tìm kiếm và gửi nền.
- Kết nối OpenAI-compatible, Anthropic, Gemini, Ollama và nhà cung cấp custom.
- Tool call có trạng thái trực quan và bước duyệt cho thao tác rủi ro.
- Terminal PowerShell, đọc/ghi/tìm tệp, tìm kiếm web và đọc nội dung URL.
- Đọc tệp lớn theo từng phần; kiểm tra và đọc tệp trong ZIP mà không giải nén đè dữ liệu.
- Bộ nhớ dài hạn qua `USER.md`, chỉ dẫn agent qua `AGENTS.md` và skill Markdown.
- Thông báo Windows, âm thanh thông báo và bảng tin trong ứng dụng.
- Nhập liệu bằng giọng nói, xem trước ảnh/video và đính kèm tệp bằng đường dẫn.
- Lưu API key bằng Windows Credential Manager khi khả dụng.

## YÊU CẦU CHẠY SOURCE

- Windows 10 hoặc Windows 11 64-bit.
- Python 3.11 trở lên.
- Node.js dùng để biên dịch frontend.

## CÀI ĐẶT

### NGƯỜI DÙNG WINDOWS

File `Nexus-AI-v1.0.0.exe` trong mục [Releases](https://github.com/huutienpham35-commits/Nexus-AI/releases) là bộ cài online dung lượng nhỏ. Khi chạy, bộ cài tải trực tiếp bản binary portable từ Release, giải nén và tạo shortcut. Thư mục cài đặt chỉ có `Nexus AI.exe` cùng `_internal`; không tải Source code, không tạo `.venv` và không yêu cầu Python hoặc Node.js trên máy đích. Máy cần kết nối Internet trong lần cài đầu tiên.

Bản `Nexus-AI-v1.0.0-Windows-x64.zip` là bản portable offline đã chứa toàn bộ runtime và thư viện trong `_internal`; cần giải nén toàn bộ trước khi chạy `Nexus AI.exe`.

### CHẠY TỪ SOURCE

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\config\requirements.txt
node .\build_tools\compile_frontend.js
.\.venv\Scripts\python.exe .\app\main.py
```

Sau khi đã tạo `.venv` và cài dependencies, có thể chạy nhanh bằng:

```powershell
.\run_app.bat
```

Entry point chính thức của source là `app/main.py`.

## BUILD EXE

```powershell
.\run_build.bat
```

Hoặc:

```powershell
.\.venv\Scripts\python.exe .\build_tools\build_exe.py
```

Kết quả được tạo tại:

```text
dist\Nexus AI\Nexus AI.exe
```

Tạo shortcut Desktop:

```powershell
.\create_shortcut.bat
```

Tạo installer EXE một file sau khi build:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_tools\build_installer.ps1
```

Tạo bootstrap online EXE dung lượng nhỏ:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_tools\build_online_installer.ps1
```

## DỮ LIỆU NGƯỜI DÙNG

Dữ liệu runtime được lưu ngoài source tại:

```text
%APPDATA%\NexusAIChat
```

Thư mục này có thể chứa lịch sử chat, settings, logs, WebEngine profile, agent memory và fallback vault. API key ưu tiên được lưu trong Windows Credential Manager.

Các dữ liệu runtime, database, log, `.vault`, settings, WebEngine cache, EXE, build output, screenshots và launcher local đều được loại khỏi Git bằng `.gitignore`. Build phát hành không chứa dữ liệu cá nhân.

## CẤU TRÚC DỰ ÁN

```text
app/             Entry point ứng dụng
assets/          Icon và tài nguyên thương hiệu
build_tools/     Frontend compiler, PyInstaller và shortcut scripts
config/          Python dependencies
core/            Agent loop, tools, bridge, settings và services
database/        SQLite models và data access
frontend/src/    React UI và CSS source
frontend/dist/   Vendor assets cần cho build offline
providers/       Provider adapters
tests/           Regression tests
ui/              Qt Designer UI
widgets/         Native Qt window và WebEngine host
```

## KIỂM THỬ

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## BẢO MẬT

- Không commit API key, token, database, settings hoặc dữ liệu chat.
- Tool ghi file, tạo skill, cập nhật agent và lệnh rủi ro phải qua bước duyệt nếu auto-approve tắt.
- URL nội bộ/private IP bị chặn trong công cụ đọc web để giảm nguy cơ SSRF.
- Nội dung web được đánh dấu là dữ liệu không đáng tin cậy trước khi đưa lại cho model.
- Tệp lớn được đọc theo từng phần thay vì nạp toàn bộ vào RAM.

## PHÁT HÀNH

Tải bản Windows mới nhất trong mục [Releases](https://github.com/huutienpham35-commits/Nexus-AI/releases).

## TÁC GIẢ

Phạm Hữu Tiến
