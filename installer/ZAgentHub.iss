; Z-AgentHub unified Windows installer (Inno Setup)
; Bundles the desktop console, Hub runtime, RAG/Weaver, zWiki-LF Wiki, an
; embedded Python runtime and ONE bundled llama.cpp runtime variant
; (cpu / vulkan / cuda, selected with /DMyVariant=<slug>). No model is baked in.

#ifndef MyVariant
#define MyVariant "cpu"
#endif
#ifndef MyVariantLabel
#define MyVariantLabel "CPU"
#endif

#define MyAppName "Z-AgentHub"
#define MyAppVersion "1.1.3"
#define MyAppPublisher "Z-Studio / PassByYou888"
#define MyAppURL "https://zpascal.net"
#define MyAppExeName "ZAgentHub.Desktop.exe"
#define PowerShl "{sys}\WindowsPowerShell\v1.0\powershell.exe"

[Setup]
AppId={{7A5C2D31-6F2E-4B8E-B3A7-9C8D4E1F6A20}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion} Windows {#MyVariantLabel}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Z-AgentHub 一体化安装程序（RAG/Weaver + zWiki-LF + {#MyVariantLabel} llama.cpp）
VersionInfoProductName={#MyAppName}
DefaultDirName={localappdata}\Programs\Z-AgentHub
DefaultGroupName=Z-AgentHub
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=Z-AgentHub-Setup-{#MyAppVersion}-win-{#MyVariant}
SetupIconFile=..\assets\icons\installer.ico
UninstallDisplayIcon={app}\bin\{#MyAppExeName}
UninstallDisplayName=Z-AgentHub
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
AllowNoIcons=no
SetupLogging=yes

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式（Z-AgentHub 控制台）"; GroupDescription: "快捷方式："; Flags: checkedonce

[Files]
Source: "stage\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Z-AgentHub 控制台"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\launch.ps1"" -View dashboard"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\z-agenthub.ico"; Comment: "启动 Z-AgentHub 桌面控制台、Hub 服务与本地 Wiki"
Name: "{group}\知识织机 · Weaver"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\launch.ps1"" -View weaver"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\weaver.ico"; Comment: "直接打开 Web 控制台的知识织机（文档入库、检索问答、Wiki 同步）"
Name: "{group}\模型与系统配置"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\configure.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\config.ico"; Comment: "选择本地或云端模型、Embedding 与 Wiki 联动"
Name: "{group}\系统诊断"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\doctor.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\doctor.ico"; Comment: "检查配置、RAG、模型端点与 Wiki 连接并保存诊断报告"
Name: "{group}\zWiki-LF Wiki"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\open_wiki.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\zwiki.ico"; Comment: "打开一体化安装的 zWiki-LF Wiki（按需自动启动）"
Name: "{group}\使用说明（README）"; Filename: "{app}\使用说明.html"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\manual.ico"; Comment: "离线使用手册"
Name: "{group}\停止后台服务"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\stop.ps1"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\stop.ico"; Comment: "停止由本安装目录启动的 Hub 与 Wiki 后台服务"
Name: "{group}\卸载 Z-AgentHub"; Filename: "{uninstallexe}"; IconFilename: "{app}\assets\icons\installer.ico"; Comment: "卸载程序（保留用户数据目录）"
Name: "{autodesktop}\Z-AgentHub"; Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\launch.ps1"" -View dashboard"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icons\z-agenthub.ico"; Tasks: desktopicon; Comment: "启动 Z-AgentHub 控制台"

[Run]
Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\postinstall.ps1"" -AppRoot ""{app}"" -Version ""{#MyAppVersion}"""; StatusMsg: "正在生成首次运行配置与数据目录..."; Flags: runhidden waituntilterminated
Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\scripts\launch.ps1"" -View dashboard"; Description: "立即启动 Z-AgentHub 控制台"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{#PowerShl}"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\stop.ps1"" -Quiet"; Flags: runhidden waituntilterminated; RunOnceId: "StopZahServices"

[UninstallDelete]
Type: files; Name: "{app}\z_agenthub.json"
Type: filesandordirs; Name: "{app}\config"
Type: filesandordirs; Name: "{app}\src\__pycache__"
Type: filesandordirs; Name: "{app}\wiki\app\__pycache__"
Type: filesandordirs; Name: "{app}\wiki\app\src\zwikilf\__pycache__"
Type: filesandordirs; Name: "{app}\python\Lib\site-packages\__pycache__"