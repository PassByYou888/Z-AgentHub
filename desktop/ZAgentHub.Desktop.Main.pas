unit ZAgentHub.Desktop.Main;

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Forms, Controls, Graphics, Dialogs, ExtCtrls, StdCtrls,
  ComCtrls, Process, LCLIntf, ZAgentHub.Desktop.Core;

type

  { TMainForm }

  TMainForm = class(TForm)
    btnNavOverview: TButton;
    btnNavChat: TButton;
    btnNavLog: TButton;
    btnNavSettings: TButton;
    btnDeployStart: TButton;
    btnStop: TButton;
    btnOpenWeb: TButton;
    btnRefresh: TButton;
    btnOpenRepo: TButton;
    btnQuit: TButton;
    btnSend: TButton;
    btnNewSession: TButton;
    btnSaveConfig: TButton;
    btnReloadConfig: TButton;
    HeaderPanel: TPanel;
    ChatMemo: TMemo;
    InputMemo: TMemo;
    lblSettingsStatus: TLabel;
    lblChatStatus: TLabel;
    LogMemo: TMemo;
    SettingsMemo: TMemo;
    MemoOverview: TMemo;
    PageOverview: TPanel;
    PageChat: TPanel;
    PageLog: TPanel;
    PageSettings: TPanel;
    SidePanel: TPanel;
    TimerChat: TTimer;
    TimerServer: TTimer;
  private
    FRepoRoot: string;
    FPythonExe: string;
    FConfigPath: string;
    FHost: string;
    FClientHost: string;
    FPort: Integer;
    FToken: string;
    FBaseURL: string;
    FServerProc: TProcess;
    FServerRunning: Boolean;
    FServiceHealthy: Boolean;
    FLogBuffer: string;
    FServerTick: Integer;
    FSessionId: string;
    FPendingTaskId: string;
    FChatBusy: Boolean;
    FChatPollTicks: Integer;
    procedure WLog(const Msg: string);
    procedure AppendLogLine(const Line: string);
    procedure ConsumeLogBuffer;
    procedure DrainServerOutput;
    function IsServerHealthy: Boolean;
    procedure ReloadRuntimeConfig;
    procedure LoadConfigToEditor;
    procedure SelectPage(const Page: string);
    procedure RefreshOverview;
    procedure UpdateButtons;
    procedure StopServer;
    procedure StartServerAndWait;
    procedure HandleTaskFinished(const Info: TChatTaskInfo);
    procedure btnNavOverviewClick(Sender: TObject);
    procedure btnNavChatClick(Sender: TObject);
    procedure btnNavLogClick(Sender: TObject);
    procedure btnNavSettingsClick(Sender: TObject);
    procedure btnDeployStartClick(Sender: TObject);
    procedure btnStopClick(Sender: TObject);
    procedure btnOpenWebClick(Sender: TObject);
    procedure btnRefreshClick(Sender: TObject);
    procedure btnOpenRepoClick(Sender: TObject);
    procedure btnQuitClick(Sender: TObject);
    procedure btnSendClick(Sender: TObject);
    procedure btnNewSessionClick(Sender: TObject);
    procedure btnSaveConfigClick(Sender: TObject);
    procedure btnReloadConfigClick(Sender: TObject);
    procedure TimerServerTimer(Sender: TObject);
    procedure TimerChatTimer(Sender: TObject);
  public
    procedure FormShow(Sender: TObject);
    procedure FormClose(Sender: TObject; var CloseAction: TCloseAction);
  end;

var
  MainForm: TMainForm;

implementation

{$R *.lfm}

const
  AGENT_DEFAULT = 'default';

procedure TMainForm.WLog(const Msg: string);
begin
  AppendLogLine('[' + FormatDateTime('hh:nn:ss', Now) + '] ' + Msg);
end;

procedure TMainForm.AppendLogLine(const Line: string);
begin
  LogMemo.Lines.Add(Line);
  if LogMemo.Lines.Count > 2000 then
  begin
    LogMemo.Lines.BeginUpdate;
    try
      while LogMemo.Lines.Count > 1500 do
        LogMemo.Lines.Delete(0);
    finally
      LogMemo.Lines.EndUpdate;
    end;
  end;
end;

procedure TMainForm.ConsumeLogBuffer;
var
  P: Integer;
  Line: string;
begin
  while True do
  begin
    P := Pos(#10, FLogBuffer);
    if P <= 0 then
      Break;
    Line := Copy(FLogBuffer, 1, P - 1);
    Delete(FLogBuffer, 1, P);
    Line := StringReplace(Line, #13, '', [rfReplaceAll]);
    AppendLogLine('[服务] ' + Line);
  end;
  if Length(FLogBuffer) > 32768 then
  begin
    AppendLogLine('[服务] ' + FLogBuffer);
    FLogBuffer := '';
  end;
end;

procedure TMainForm.DrainServerOutput;
var
  Chunk: string;
begin
  if FServerProc = nil then
    Exit;
  try
    while ReadStreamAvailable(FServerProc.Output, Chunk) do
    begin
      if Chunk <> '' then
      begin
        FLogBuffer := FLogBuffer + Chunk;
        ConsumeLogBuffer;
      end;
    end;
  except
    on E: Exception do
      WLog('读取服务输出异常：' + E.Message);
  end;
end;

function TMainForm.IsServerHealthy: Boolean;
var
  Resp, Err: string;
  Code: Integer;
  Compact: string;
begin
  Result := False;
  if FBaseURL = '' then
    Exit;
  if not HttpRequest('GET', FBaseURL + '/healthz', '', '', Resp, Code, Err) then
    Exit;
  Compact := StringReplace(Resp, ' ', '', [rfReplaceAll]);
  Result := (Code = 200) and (Pos('"ok":true', Compact) > 0);
end;

procedure TMainForm.UpdateButtons;
begin
  btnDeployStart.Enabled := not FServerRunning;
  btnStop.Enabled := FServerRunning;
  btnSend.Enabled := not FChatBusy;
  btnNewSession.Enabled := not FChatBusy;
  if FServerRunning then
    btnDeployStart.Caption := '服务运行中'
  else
    btnDeployStart.Caption := '一键部署并启动';
end;

procedure TMainForm.SelectPage(const Page: string);
begin
  PageOverview.Visible := Page = 'overview';
  PageChat.Visible := Page = 'chat';
  PageLog.Visible := Page = 'log';
  PageSettings.Visible := Page = 'settings';
  btnNavOverview.Font.Style := [];
  btnNavChat.Font.Style := [];
  btnNavLog.Font.Style := [];
  btnNavSettings.Font.Style := [];
  if Page = 'overview' then
  begin
    btnNavOverview.Font.Style := [fsBold];
    RefreshOverview;
  end
  else if Page = 'chat' then
  begin
    btnNavChat.Font.Style := [fsBold];
    if not FServerRunning then
      lblChatStatus.Caption := '就绪：请先切到“概览”一键部署并启动服务'
    else
      lblChatStatus.Caption := '服务已连接：' + FBaseURL;
  end
  else if Page = 'log' then
  begin
    btnNavLog.Font.Style := [fsBold];
    LogMemo.SelStart := Length(LogMemo.Text);
    LogMemo.SelLength := 0;
  end
  else if Page = 'settings' then
  begin
    btnNavSettings.Font.Style := [fsBold];
    LoadConfigToEditor;
  end;
end;

procedure TMainForm.ReloadRuntimeConfig;
var
  UsedDefault: Boolean;
begin
  LoadConfigValues(FConfigPath, FHost, FPort, FToken, UsedDefault);
  FClientHost := FHost;
  if (FClientHost = '0.0.0.0') or (FClientHost = '::') then
    FClientHost := '127.0.0.1';
  FBaseURL := 'http://' + FClientHost + ':' + IntToStr(FPort);
  if UsedDefault then
    lblSettingsStatus.Caption := '配置已加载 · 本地令牌 · ' + FBaseURL
  else
    lblSettingsStatus.Caption := '配置已加载 · ' + FBaseURL;
end;

procedure TMainForm.LoadConfigToEditor;
var
  Err: string;
begin
  if not FileExists(FConfigPath) then
  begin
    if not EnsureLocalConfig(FRepoRoot, FConfigPath, Err) then
    begin
      lblSettingsStatus.Caption := '配置缺失：' + Err;
      Exit;
    end;
  end;
  try
    SettingsMemo.Lines.BeginUpdate;
    try
      SettingsMemo.Lines.LoadFromFile(FConfigPath);
    finally
      SettingsMemo.Lines.EndUpdate;
    end;
  except
    on E: Exception do
      lblSettingsStatus.Caption := '读取配置失败：' + E.Message;
  end;
  ReloadRuntimeConfig;
end;

procedure TMainForm.RefreshOverview;
var
  HealthText: string;
begin
  if FServerRunning then
  begin
    if FServiceHealthy then
      HealthText := '● 运行中（/healthz 健康检查通过）'
    else
      HealthText := '● 进程已启动（等待 /healthz 健康检查）';
  end
  else
    HealthText := '○ 未启动';

  MemoOverview.Lines.BeginUpdate;
  try
    MemoOverview.Lines.Clear;
    MemoOverview.Lines.Add('Z-AgentHub 桌面控制台  v1.1.1');
    MemoOverview.Lines.Add('========================================');
    MemoOverview.Lines.Add('');
    MemoOverview.Lines.Add('【服务状态】 ' + HealthText);
    MemoOverview.Lines.Add('【服务地址】 ' + FBaseURL + '/');
    MemoOverview.Lines.Add('【Web 控制台】 点击左侧“打开 Web 控制台”，或在浏览器打开上面的地址');
    MemoOverview.Lines.Add('');
    MemoOverview.Lines.Add('【仓库目录】 ' + FRepoRoot);
    MemoOverview.Lines.Add('【Python】   ' + FPythonExe);
    MemoOverview.Lines.Add('【配置文件】 ' + FConfigPath);
    MemoOverview.Lines.Add('【当前会话】 ' + FSessionId);
    MemoOverview.Lines.Add('');
    MemoOverview.Lines.Add('【MCP 编程语言支持】 26 / 26 种目标语言');
    MemoOverview.Lines.Add('来源：LingoFuse-Tools / src / pascal_c_to_mcp');
    MemoOverview.Lines.Add('');
    MemoOverview.Lines.Add('Pascal · Python · C++ · C# · Rust · Node.js · TypeScript · Go · Java · Kotlin');
    MemoOverview.Lines.Add('Ruby · Dart · Swift · Zig · Nim · VB.NET · Elixir · Erlang · Julia · R');
    MemoOverview.Lines.Add('Fortran · Lean 4 · Gleam · MoonBit · V · Odin');
    MemoOverview.Lines.Add('');
    MemoOverview.Lines.Add('【快速开始】');
    MemoOverview.Lines.Add('1. 点击左侧“一键部署并启动”：自动检查配置、启动 HTTP 服务并等待健康检查。');
    MemoOverview.Lines.Add('2. 切到“智能对话”，输入消息发送，即可与智能体实时对话。');
    MemoOverview.Lines.Add('3. “服务日志”实时显示服务输出；“设置”可编辑 z_agenthub.json 并保存。');
    MemoOverview.Lines.Add('4. “停止 HTTP 服务”可安全结束由本控制台启动的服务进程。');
  finally
    MemoOverview.Lines.EndUpdate;
  end;
  MemoOverview.SelStart := 0;
  MemoOverview.SelLength := 0;
end;

procedure TMainForm.StopServer;
var
  I: Integer;
  Chunk: string;
begin
  TimerServer.Enabled := False;
  if FServerProc <> nil then
  begin
    try
      DrainServerOutput;
      if FServerProc.Running then
      begin
        WLog('正在停止服务进程 PID=' + IntToStr(FServerProc.ProcessID) + ' …');
        FServerProc.Terminate(0);
        I := 0;
        while FServerProc.Running and (I < 60) do
        begin
          Sleep(50);
          Application.ProcessMessages;
          Inc(I);
        end;
      end;
      DrainServerOutput;
      while ReadStreamAvailable(FServerProc.Output, Chunk) do
        if Chunk <> '' then
        begin
          FLogBuffer := FLogBuffer + Chunk;
          ConsumeLogBuffer;
        end;
      if FLogBuffer <> '' then
      begin
        AppendLogLine('[服务] ' + FLogBuffer);
        FLogBuffer := '';
      end;
    except
      on E: Exception do
        WLog('停止服务时出现异常：' + E.Message);
    end;
    FServerProc.Free;
    FServerProc := nil;
  end;
  FServerRunning := False;
  FServiceHealthy := False;
  FChatBusy := False;
  FPendingTaskId := '';
  lblChatStatus.Caption := '服务已停止';
  UpdateButtons;
  RefreshOverview;
  WLog('服务已停止。');
end;

procedure TMainForm.StartServerAndWait;
var
  I: Integer;
  Err, Detail: string;
  ScriptServer: string;
  AllOk: Boolean;
begin
  WLog('=== 一键部署并启动 ===');
  if FServerRunning then
  begin
    WLog('服务已经在运行：' + FBaseURL);
    RefreshOverview;
    Exit;
  end;
  ScriptServer := JoinPath(JoinPath(FRepoRoot, 'src'), 'hub_server.py');
  if not FileExists(ScriptServer) then
  begin
    WLog('部署失败：未找到 ' + ScriptServer);
    ShowMessage('未找到服务脚本：' + ScriptServer);
    Exit;
  end;
  if not EnsureLocalConfig(FRepoRoot, FConfigPath, Err) then
  begin
    WLog('部署失败：' + Err);
    ShowMessage(Err);
    Exit;
  end;
  LoadConfigToEditor;
  WLog('检查配置：' + FConfigPath);
  lblSettingsStatus.Caption := '正在检查配置…';
  Application.ProcessMessages;
  AllOk := CheckPythonConfig(FRepoRoot, FPythonExe, FConfigPath, Detail);
  if AllOk then
  begin
    if Detail <> '' then
      WLog('配置检查输出：ok=true（已完成详细校验）');
    WLog('配置检查通过，准备启动 ' + FBaseURL);
  end
  else
  begin
    if Detail <> '' then
    begin
      if Length(Detail) > 500 then
        WLog('配置检查输出：' + Copy(Detail, 1, 500) + ' …（输出较长，已截断）')
      else
        WLog('配置检查输出：' + StringReplace(Detail, #13, '', [rfReplaceAll]));
    end;
    lblSettingsStatus.Caption := '配置检查失败';
    WLog('部署中止：配置检查未通过。');
    ShowMessage('配置检查未通过，请查看“服务日志”或“设置”页。' + sLineBreak + Detail);
    Exit;
  end;
  TimerServer.Enabled := False;
  FLogBuffer := '';
  FServerProc := TProcess.Create(nil);
  try
    FServerProc.Executable := FPythonExe;
    FServerProc.CurrentDirectory := FRepoRoot;
    FServerProc.Parameters.Add('-X');
    FServerProc.Parameters.Add('utf8');
    FServerProc.Parameters.Add(ScriptServer);
    FServerProc.Parameters.Add('--config');
    FServerProc.Parameters.Add(FConfigPath);
    FServerProc.Parameters.Add('--host');
    FServerProc.Parameters.Add(FHost);
    FServerProc.Parameters.Add('--port');
    FServerProc.Parameters.Add(IntToStr(FPort));
    FServerProc.Parameters.Add('--quiet');
    FServerProc.Options := [poNoConsole, poUsePipes, poStderrToOutPut];
    FServerProc.Execute;
  except
    on E: Exception do
    begin
      WLog('启动失败：' + E.Message);
      ShowMessage('启动服务进程失败：' + E.Message);
      FServerProc.Free;
      FServerProc := nil;
      TimerServer.Enabled := True;
      Exit;
    end;
  end;
  FServerRunning := True;
  FServiceHealthy := False;
  WLog('服务进程已启动，PID=' + IntToStr(FServerProc.ProcessID));
  UpdateButtons;
  lblSettingsStatus.Caption := '服务启动中，等待健康检查…';
  // Wait for /healthz, keeping the GUI responsive.
  for I := 1 to 32 do
  begin
    Application.ProcessMessages;
    Sleep(250);
    DrainServerOutput;
    if not FServerProc.Running then
      Break;
    if IsServerHealthy then
    begin
      FServiceHealthy := True;
      Break;
    end;
  end;
  if FServerRunning and (not FServerProc.Running) then
  begin
    WLog('服务进程提前退出，ExitStatus=' + IntToStr(FServerProc.ExitStatus));
    DrainServerOutput;
    FServerProc.Free;
    FServerProc := nil;
    FServerRunning := False;
    FServiceHealthy := False;
    lblSettingsStatus.Caption := '启动失败：服务进程提前退出';
    ShowMessage('服务进程启动失败，详情请看“服务日志”。');
  end
  else if FServiceHealthy then
  begin
    WLog('健康检查通过，服务就绪：' + FBaseURL + '/');
    lblSettingsStatus.Caption := '服务运行中 · ' + FBaseURL;
  end
  else
  begin
    WLog('健康检查暂未返回成功，服务进程仍在运行，请稍候观察日志。');
    lblSettingsStatus.Caption := '服务启动中：' + FBaseURL;
  end;
  TimerServer.Enabled := True;
  UpdateButtons;
  RefreshOverview;
end;

procedure TMainForm.HandleTaskFinished(const Info: TChatTaskInfo);
var
  AnswerText: string;
begin
  FChatBusy := False;
  FPendingTaskId := '';
  FChatPollTicks := 0;
  UpdateButtons;
  if Info.Status = 'succeeded' then
  begin
    AnswerText := Info.Answer;
    if AnswerText = '' then
      AnswerText := '（任务已完成，无回答内容）';
    ChatMemo.Lines.Add('【智能体】 ' + FormatDateTime('hh:nn:ss', Now));
    ChatMemo.Lines.Add(AnswerText);
    ChatMemo.Lines.Add('');
    lblChatStatus.Caption := '就绪 · 上一条任务已完成';
  end
  else
  begin
    ChatMemo.Lines.Add('【任务' + Info.Status + '】 ' + FormatDateTime('hh:nn:ss', Now));
    ChatMemo.Lines.Add('任务 ' + Info.TaskId + '：' + Info.ErrorText);
    ChatMemo.Lines.Add('');
    lblChatStatus.Caption := '任务' + Info.Status + '：' + Info.TaskId;
  end;
  if ChatMemo.Lines.Count > 0 then
  begin
    ChatMemo.SelStart := Length(ChatMemo.Text);
    ChatMemo.SelLength := 0;
  end;
end;

procedure TMainForm.FormShow(Sender: TObject);
begin
  FRepoRoot := FindRepoRoot(ExtractFileDir(ParamStr(0)));
  FPythonExe := FindPythonExe;
  FConfigPath := JoinPath(FRepoRoot, 'z_agenthub.json');
  FServerProc := nil;
  FServerRunning := False;
  FServiceHealthy := False;
  FLogBuffer := '';
  FServerTick := 0;
  FSessionId := '';
  FPendingTaskId := '';
  FChatBusy := False;
  FChatPollTicks := 0;
  FHost := '127.0.0.1';
  FClientHost := FHost;
  FPort := 19200;
  FBaseURL := 'http://127.0.0.1:19200';

  // Visual controls come exclusively from the Lazarus Form Designer (.lfm).
  // This block only applies runtime styles/state and wires events.
  SidePanel.Color := RGBToColor(245, 247, 251);
  PageOverview.Color := clWhite;
  PageChat.Color := clWhite;
  PageLog.Color := clWhite;
  PageSettings.Color := clWhite;

  MemoOverview.Clear;
  MemoOverview.ReadOnly := True;
  MemoOverview.WordWrap := True;
  MemoOverview.ScrollBars := ssAutoVertical;
  MemoOverview.Color := RGBToColor(248, 250, 252);
  MemoOverview.Font.Size := 12;
  MemoOverview.Left := 24;
  MemoOverview.Top := 60;
  MemoOverview.Width := PageOverview.ClientWidth - 48;
  MemoOverview.Height := PageOverview.ClientHeight - 84;
  MemoOverview.Anchors := [akTop, akLeft, akRight, akBottom];

  ChatMemo.Clear;
  ChatMemo.ReadOnly := True;
  ChatMemo.ScrollBars := ssAutoVertical;
  ChatMemo.WordWrap := True;
  ChatMemo.Color := RGBToColor(248, 250, 252);
  ChatMemo.Font.Size := 12;
  InputMemo.Clear;
  InputMemo.WordWrap := True;
  InputMemo.ScrollBars := ssAutoVertical;
  InputMemo.Font.Size := 12;

  LogMemo.Clear;
  LogMemo.ReadOnly := True;
  LogMemo.WordWrap := False;
  LogMemo.ScrollBars := ssAutoBoth;
  LogMemo.Color := RGBToColor(18, 22, 30);
  LogMemo.Font.Name := 'Consolas';
  LogMemo.Font.Size := 12;
  LogMemo.Font.Color := RGBToColor(220, 228, 240);

  SettingsMemo.WordWrap := False;
  SettingsMemo.ScrollBars := ssAutoBoth;
  SettingsMemo.Font.Name := 'Consolas';
  SettingsMemo.Font.Size := 12;
  SettingsMemo.Font.Color := clBlack;

  lblChatStatus.Caption := '就绪：请先一键部署并启动服务';
  lblSettingsStatus.Caption := '就绪';

  btnNavOverview.OnClick := @btnNavOverviewClick;
  btnNavChat.OnClick := @btnNavChatClick;
  btnNavLog.OnClick := @btnNavLogClick;
  btnNavSettings.OnClick := @btnNavSettingsClick;
  btnDeployStart.OnClick := @btnDeployStartClick;
  btnStop.OnClick := @btnStopClick;
  btnOpenWeb.OnClick := @btnOpenWebClick;
  btnRefresh.OnClick := @btnRefreshClick;
  btnOpenRepo.OnClick := @btnOpenRepoClick;
  btnQuit.OnClick := @btnQuitClick;
  btnSend.OnClick := @btnSendClick;
  btnNewSession.OnClick := @btnNewSessionClick;
  btnSaveConfig.OnClick := @btnSaveConfigClick;
  btnReloadConfig.OnClick := @btnReloadConfigClick;
  TimerServer.OnTimer := @TimerServerTimer;
  TimerChat.OnTimer := @TimerChatTimer;
  TimerServer.Interval := 600;
  TimerChat.Interval := 900;

  ReloadRuntimeConfig;
  LoadConfigToEditor;
  UpdateButtons;
  SelectPage('overview');
  WLog('桌面控制台已启动。');
  WLog('仓库：' + FRepoRoot);
  WLog('Python：' + FPythonExe);
  WLog('配置：' + FConfigPath);
  WLog('服务目标：' + FBaseURL);
  TimerServer.Enabled := True;
  TimerChat.Enabled := True;
end;

procedure TMainForm.FormClose(Sender: TObject; var CloseAction: TCloseAction);
begin
  TimerServer.Enabled := False;
  TimerChat.Enabled := False;
  if FServerProc <> nil then
  begin
    try
      if FServerProc.Running then
      begin
        FServerProc.Terminate(0);
        Sleep(100);
      end;
    except
    end;
    FServerProc.Free;
    FServerProc := nil;
  end;
  FServerRunning := False;
end;

procedure TMainForm.btnNavOverviewClick(Sender: TObject);
begin
  SelectPage('overview');
end;

procedure TMainForm.btnNavChatClick(Sender: TObject);
begin
  SelectPage('chat');
end;

procedure TMainForm.btnNavLogClick(Sender: TObject);
begin
  SelectPage('log');
end;

procedure TMainForm.btnNavSettingsClick(Sender: TObject);
begin
  SelectPage('settings');
end;

procedure TMainForm.btnDeployStartClick(Sender: TObject);
begin
  StartServerAndWait;
end;

procedure TMainForm.btnStopClick(Sender: TObject);
begin
  StopServer;
end;

procedure TMainForm.btnOpenWebClick(Sender: TObject);
begin
  if not (FServerRunning and IsServerHealthy) then
  begin
    ShowMessage('服务尚未启动或尚未就绪，请先点击“一键部署并启动”。');
    Exit;
  end;
  WLog('在系统浏览器中打开 Web 控制台：' + FBaseURL + '/');
  if not OpenURL(FBaseURL + '/') then
    ShowMessage('无法打开浏览器，请手动访问：' + FBaseURL + '/');
end;

procedure TMainForm.btnRefreshClick(Sender: TObject);
begin
  DrainServerOutput;
  if FServerRunning then
    FServiceHealthy := IsServerHealthy
  else
    FServiceHealthy := False;
  RefreshOverview;
  WLog('已刷新状态：' + FBaseURL + '（' + BoolToStr(FServiceHealthy, '健康', '未就绪') + '）');
end;

procedure TMainForm.btnOpenRepoClick(Sender: TObject);
var
  URL: string;
begin
  URL := 'file:///' + StringReplace(FRepoRoot, '\', '/', [rfReplaceAll]);
  if not OpenURL(URL) then
    ShowMessage('仓库目录：' + FRepoRoot);
end;

procedure TMainForm.btnQuitClick(Sender: TObject);
begin
  Close;
end;

procedure TMainForm.btnSendClick(Sender: TObject);
var
  Msg, Err, TaskId, Sid, DisplayMsg: string;
begin
  if FChatBusy then
    Exit;
  Msg := Trim(InputMemo.Text);
  if Msg = '' then
  begin
    lblChatStatus.Caption := '请输入消息内容';
    Exit;
  end;
  if not (FServerRunning and IsServerHealthy) then
  begin
    lblChatStatus.Caption := '服务未就绪：请先在“概览”点击“一键部署并启动”';
    Exit;
  end;
  InputMemo.Clear;
  DisplayMsg := StringReplace(Msg, #13#10, #10, [rfReplaceAll]);
  ChatMemo.Lines.Add('【你】 ' + FormatDateTime('hh:nn:ss', Now));
  ChatMemo.Lines.Add(DisplayMsg);
  ChatMemo.Lines.Add('');
  lblChatStatus.Caption := '正在创建会话并提交消息…';
  Application.ProcessMessages;
  if FSessionId = '' then
  begin
    if not CreateSession(FBaseURL, FToken, AGENT_DEFAULT, Sid, Err) then
    begin
      ChatMemo.Lines.Add('【错误】 ' + Err);
      ChatMemo.Lines.Add('');
      lblChatStatus.Caption := '创建会话失败：' + Err;
      WLog('创建会话失败：' + Err);
      Exit;
    end;
    FSessionId := Sid;
    WLog('已创建会话：' + FSessionId);
  end;
  if not SendSessionMessage(FBaseURL, FToken, FSessionId, AGENT_DEFAULT, Msg, TaskId, Err) then
  begin
    ChatMemo.Lines.Add('【错误】 ' + Err);
    ChatMemo.Lines.Add('');
    lblChatStatus.Caption := '发送失败：' + Err;
    WLog('发送消息失败：' + Err);
    Exit;
  end;
  FPendingTaskId := TaskId;
  FChatBusy := True;
  FChatPollTicks := 0;
  UpdateButtons;
  lblChatStatus.Caption := '任务运行中：' + TaskId + ' · 正在等待智能体响应…';
  ChatMemo.Lines.Add('【系统】 任务已提交：' + TaskId + '（实时轮询中）');
  ChatMemo.SelStart := Length(ChatMemo.Text);
  ChatMemo.SelLength := 0;
end;

procedure TMainForm.btnNewSessionClick(Sender: TObject);
var
  Sid, Err: string;
begin
  if FChatBusy then
    Exit;
  if not (FServerRunning and IsServerHealthy) then
  begin
    lblChatStatus.Caption := '服务未就绪：请先一键部署并启动';
    Exit;
  end;
  if not CreateSession(FBaseURL, FToken, AGENT_DEFAULT, Sid, Err) then
  begin
    lblChatStatus.Caption := '创建会话失败：' + Err;
    Exit;
  end;
  FSessionId := Sid;
  ChatMemo.Clear;
  lblChatStatus.Caption := '新会话已创建：' + FSessionId;
  WLog('已创建新会话：' + FSessionId);
end;

procedure TMainForm.btnSaveConfigClick(Sender: TObject);
begin
  try
    SettingsMemo.Lines.SaveToFile(FConfigPath);
  except
    on E: Exception do
    begin
      lblSettingsStatus.Caption := '保存失败：' + E.Message;
      ShowMessage('保存配置失败：' + E.Message);
      Exit;
    end;
  end;
  ReloadRuntimeConfig;
  if FServerRunning then
    lblSettingsStatus.Caption := '已保存：' + FBaseURL + '（重启服务后生效）'
  else
    lblSettingsStatus.Caption := '已保存并应用：' + FBaseURL;
  WLog('配置文件已保存：' + FConfigPath);
  RefreshOverview;
end;

procedure TMainForm.btnReloadConfigClick(Sender: TObject);
begin
  LoadConfigToEditor;
  WLog('已重新载入配置：' + FConfigPath);
  RefreshOverview;
end;

procedure TMainForm.TimerServerTimer(Sender: TObject);
var
  WasRunning: Boolean;
begin
  DrainServerOutput;
  WasRunning := FServerRunning;
  if FServerRunning then
  begin
    if (FServerProc = nil) or (not FServerProc.Running) then
    begin
      if FServerProc <> nil then
      begin
        DrainServerOutput;
        WLog('服务进程已退出，ExitStatus=' + IntToStr(FServerProc.ExitStatus));
        FServerProc.Free;
        FServerProc := nil;
      end;
      FServerRunning := False;
      FServiceHealthy := False;
      FChatBusy := False;
      FPendingTaskId := '';
      lblChatStatus.Caption := '服务已停止';
      UpdateButtons;
      if PageOverview.Visible then
        RefreshOverview;
      Exit;
    end;
    Inc(FServerTick);
    if (FServerTick mod 3) = 1 then
    begin
      FServiceHealthy := IsServerHealthy;
      if PageOverview.Visible and ((FServerTick mod 9) = 1) then
        RefreshOverview;
    end;
  end
  else
  begin
    if WasRunning then
      UpdateButtons;
  end;
end;

procedure TMainForm.TimerChatTimer(Sender: TObject);
var
  Info: TChatTaskInfo;
  Err: string;
begin
  if not FChatBusy then
    Exit;
  if FPendingTaskId = '' then
    Exit;
  if not FServerRunning then
  begin
    FChatBusy := False;
    FPendingTaskId := '';
    UpdateButtons;
    lblChatStatus.Caption := '服务已停止，等待中的任务已中断';
    Exit;
  end;
  try
    if not FetchTask(FBaseURL, FToken, FPendingTaskId, Info, Err) then
    begin
      lblChatStatus.Caption := '轮询任务失败（稍后重试）：' + Err;
      Exit;
    end;
  except
    on E: Exception do
    begin
      lblChatStatus.Caption := '轮询任务异常：' + E.Message;
      Exit;
    end;
  end;
  if IsTerminalStatus(Info.Status) then
  begin
    WLog('任务 ' + Info.TaskId + ' 完成，状态=' + Info.Status);
    HandleTaskFinished(Info);
  end
  else
  begin
    Inc(FChatPollTicks);
    lblChatStatus.Caption := '任务运行中：' + FPendingTaskId + ' · ' + Info.Status +
      ' · 已等待约 ' + IntToStr(FChatPollTicks) + ' 秒';
  end;
end;

end.