unit ZAgentHub.Desktop.Main;

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Types, Forms, Controls, Graphics, Dialogs, ExtCtrls,
  StdCtrls, ComCtrls, Process, LCLIntf,
  {$IFDEF MSWINDOWS}Windows,{$ENDIF}
  ZAgentHub.Desktop.Core;

type
  THitTarget = (htNone, htMin, htClose, htNavOverview, htNavChat, htNavLog,
    htNavSettings, htDeploy, htStop, htOpenWeb, htRefresh, htOpenRepo, htQuit,
    htSend, htNewSession, htSaveConfig, htReloadConfig);

  THitRec = record
    Target: THitTarget;
    R: TRect;
  end;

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
    FWikiProc: TProcess;
    FWikiStartedByUs: Boolean;
    FWikiEnabled: Boolean;
    FWikiBaseURL: string;
    FAutoStartPending: Boolean;
    FLogBuffer: string;
    FServerTick: Integer;
    FSessionId: string;
    FPendingTaskId: string;
    FChatBusy: Boolean;
    FChatPollTicks: Integer;
    FInitialized: Boolean;
    FShowEntered: Boolean;
    FActivePage: string;
    FHover: THitTarget;
    FHitRects: array[0..31] of THitRec;
    FHitCount: Integer;
    // Theme palette
    C_Bg, C_TitleBg, C_SideBg, C_Panel, C_Panel2, C_InputBg, C_Border,
    C_Text, C_Muted, C_Accent, C_OnAccent, C_AccentHover, C_AccentSoft,
    C_AccentBorder, C_Secondary, C_SecondaryHover, C_SecondaryBorder,
    C_Ok, C_OkSoft, C_OkBorder, C_Warn, C_WarnSoft, C_WarnBorder,
    C_Danger, C_DangerSoft, C_DangerBorder: TColor;
    procedure InitTheme;
    function MakeColor(RGB: LongWord): TColor;
    procedure AddHit(T: THitTarget; const R: TRect);
    function HitAt(X, Y: Integer): THitTarget;
    procedure HandleHit(T: THitTarget);
    function ContentLeft: Integer;
    function ContentWidth: Integer;
    function PtIn(const R: TRect; X, Y: Integer): Boolean;
    procedure SetFont(const AName: string; ASize: Integer; ABold: Boolean; AColor: TColor);
    procedure FillRound(const R: TRect; ARadius: Integer; AFillColor, ABorderColor: TColor; ABorderWidth: Integer = 1);
    procedure DrawTextL(X, Y: Integer; const S: string; AColor: TColor; ASize: Integer = 12; ABold: Boolean = False);
    procedure DrawTextC(const R: TRect; const S: string; AColor: TColor; ASize: Integer = 12; ABold: Boolean = False);
    function FitText(const S: string; MaxW: Integer): string;
    procedure DrawButton(const R: TRect; const ACaption: string; Kind: Integer;
      AEnabled: Boolean; Target: THitTarget);
    procedure DrawPill(const R: TRect; const AText: string; AFillColor, ABorderColor, ATextColor: TColor);
    procedure DrawNavItem(const R: TRect; const ACaption: string; AActive: Boolean;
      Target: THitTarget);
    procedure DrawTitleBar(W: Integer);
    procedure DrawSidebar(H: Integer);
    procedure DrawPageHeader(const Title, Subtitle: string; W: Integer);
    procedure DrawOverview;
    procedure DrawChatPage;
    procedure DrawLogPage;
    procedure DrawSettingsPage;
    procedure DrawChips(X, Y, MaxW: Integer);
    procedure UpdateMemoLayout;
    procedure UpdateMemoVisibility;
    procedure FormPaint(Sender: TObject);
    procedure FormResize(Sender: TObject);
    procedure FormMouseMove(Sender: TObject; Shift: TShiftState; X, Y: Integer);
    procedure FormMouseDown(Sender: TObject; Button: TMouseButton; Shift: TShiftState; X, Y: Integer);
    procedure FormMouseLeave(Sender: TObject);
    procedure FormActivate(Sender: TObject);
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
    procedure LoadWikiSettings;
    function WikiHealthy: Boolean;
    function FindWikiScript: string;
    function FindWikiPython: string;
    function FindWikiConfig: string;
    procedure StartWikiIfNeeded;
    procedure StopWiki;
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

function EncodeUrlPart(const S: string): string;
const
  Hex = '0123456789ABCDEF';
var
  I: Integer;
  Ch: Char;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    Ch := S[I];
    if Ch in ['A'..'Z', 'a'..'z', '0'..'9', '-', '_', '.', '~'] then
      Result := Result + Ch
    else
      Result := Result + '%' + Hex[(Ord(Ch) shr 4) + 1] + Hex[(Ord(Ch) and 15) + 1];
  end;
end;

function R4(AL, AT, AR, AB: Integer): TRect;
begin
  Result.Left := AL;
  Result.Top := AT;
  Result.Right := AR;
  Result.Bottom := AB;
end;

{$IFDEF MSWINDOWS}
function SetWindowTheme(hWnd: HWND; pszSubAppName, pszSubIdList: PWideChar): LongInt;
  stdcall; external 'uxtheme.dll';

procedure StyleDarkScroll(C: TWinControl);
begin
  if C.HandleAllocated then
    SetWindowTheme(C.Handle, 'DarkMode_Explorer', nil);
end;
{$ENDIF}

const
  AGENT_DEFAULT = 'default';
  SIDEBAR_W = 236;
  TITLE_H = 44;
  PAGE_PAD = 26;
  BODY_TOP = 132;
  LANGS: array[0..25] of string = (
    'Pascal', 'Python', 'C++', 'C#', 'Rust', 'Node.js', 'TypeScript', 'Go',
    'Java', 'Kotlin', 'Ruby', 'Dart', 'Swift', 'Zig', 'Nim', 'VB.NET',
    'Elixir', 'Erlang', 'Julia', 'R', 'Fortran', 'Lean 4', 'Gleam',
    'MoonBit', 'V', 'Odin'
  );

function TMainForm.MakeColor(RGB: LongWord): TColor;
begin
  Result := RGBToColor((RGB shr 16) and $FF, (RGB shr 8) and $FF, RGB and $FF);
end;

procedure TMainForm.InitTheme;
begin
  // Flux Workbench dark tokens shared with Z-Studio 2.15 / Z-AgentChat / ZSearch Studio.
  C_Bg := MakeColor($0B1120);
  C_TitleBg := MakeColor($0E172A);
  C_SideBg := MakeColor($080F1E);
  C_Panel := MakeColor($111A2E);
  C_Panel2 := MakeColor($17233C);
  C_InputBg := MakeColor($0E172A);
  C_Border := MakeColor($2A3A55);
  C_Text := MakeColor($E6EEF9);
  C_Muted := MakeColor($94A3B8);
  C_Accent := MakeColor($818CF8);
  C_OnAccent := MakeColor($0B1120);
  C_AccentHover := MakeColor($A5B4FC);
  C_AccentSoft := MakeColor($1E2A4F);
  C_AccentBorder := MakeColor($3B4A8A);
  C_Secondary := MakeColor($1F2D48);
  C_SecondaryHover := MakeColor($2A3F63);
  C_SecondaryBorder := MakeColor($3A537E);
  C_Ok := MakeColor($34D399);
  C_OkSoft := MakeColor($123A32);
  C_OkBorder := MakeColor($1F6E5A);
  C_Warn := MakeColor($FBBF24);
  C_WarnSoft := MakeColor($422006);
  C_WarnBorder := MakeColor($6B4A12);
  C_Danger := MakeColor($FB7185);
  C_DangerSoft := MakeColor($3E1A27);
  C_DangerBorder := MakeColor($6D2B3F);
end;

function TMainForm.ContentLeft: Integer;
begin
  Result := SIDEBAR_W + PAGE_PAD;
end;

function TMainForm.ContentWidth: Integer;
begin
  Result := ClientWidth - SIDEBAR_W - 2 * PAGE_PAD;
end;

function TMainForm.PtIn(const R: TRect; X, Y: Integer): Boolean;
begin
  Result := (X >= R.Left) and (X < R.Right) and (Y >= R.Top) and (Y < R.Bottom);
end;

procedure TMainForm.AddHit(T: THitTarget; const R: TRect);
begin
  if FHitCount <= High(FHitRects) then
  begin
    FHitRects[FHitCount].Target := T;
    FHitRects[FHitCount].R := R;
    Inc(FHitCount);
  end;
end;

function TMainForm.HitAt(X, Y: Integer): THitTarget;
var
  I: Integer;
begin
  Result := htNone;
  for I := 0 to FHitCount - 1 do
    if PtIn(FHitRects[I].R, X, Y) then
      Exit(FHitRects[I].Target);
end;

procedure TMainForm.HandleHit(T: THitTarget);
begin
  case T of
    htMin: Application.Minimize;
    htClose: Close;
    htNavOverview: btnNavOverviewClick(nil);
    htNavChat: btnNavChatClick(nil);
    htNavLog: btnNavLogClick(nil);
    htNavSettings: btnNavSettingsClick(nil);
    htDeploy: btnDeployStartClick(nil);
    htStop: btnStopClick(nil);
    htOpenWeb: btnOpenWebClick(nil);
    htRefresh: btnRefreshClick(nil);
    htOpenRepo: btnOpenRepoClick(nil);
    htQuit: btnQuitClick(nil);
    htSend: btnSendClick(nil);
    htNewSession: btnNewSessionClick(nil);
    htSaveConfig: btnSaveConfigClick(nil);
    htReloadConfig: btnReloadConfigClick(nil);
  end;
end;

procedure TMainForm.SetFont(const AName: string; ASize: Integer; ABold: Boolean; AColor: TColor);
begin
  Canvas.Font.Name := AName;
  Canvas.Font.Size := ASize;
  Canvas.Font.Quality := fqClearType;
  if ABold then
    Canvas.Font.Style := [fsBold]
  else
    Canvas.Font.Style := [];
  Canvas.Font.Color := AColor;
end;

procedure TMainForm.FillRound(const R: TRect; ARadius: Integer; AFillColor, ABorderColor: TColor; ABorderWidth: Integer = 1);
begin
  Canvas.Pen.Style := psClear;
  Canvas.Brush.Style := bsSolid;
  Canvas.Brush.Color := AFillColor;
  Canvas.RoundRect(R.Left, R.Top, R.Right, R.Bottom, ARadius * 2, ARadius * 2);
  if (ABorderWidth > 0) and (ABorderColor <> clNone) then
  begin
    Canvas.Pen.Style := psSolid;
    Canvas.Pen.Color := ABorderColor;
    Canvas.Pen.Width := ABorderWidth;
    Canvas.Brush.Style := bsClear;
    Canvas.RoundRect(R.Left, R.Top, R.Right, R.Bottom, ARadius * 2, ARadius * 2);
    Canvas.Pen.Width := 1;
  end;
end;

procedure TMainForm.DrawTextL(X, Y: Integer; const S: string; AColor: TColor; ASize: Integer = 12; ABold: Boolean = False);
begin
  SetFont('Microsoft YaHei UI', ASize, ABold, AColor);
  Canvas.Brush.Style := bsClear;
  Canvas.TextOut(X, Y, S);
end;

procedure TMainForm.DrawTextC(const R: TRect; const S: string; AColor: TColor; ASize: Integer = 12; ABold: Boolean = False);
var
  TW, TH, X, Y: Integer;
begin
  SetFont('Microsoft YaHei UI', ASize, ABold, AColor);
  Canvas.Brush.Style := bsClear;
  TW := Canvas.TextWidth(S);
  TH := Canvas.TextHeight(S);
  X := R.Left + (R.Right - R.Left - TW) div 2;
  Y := R.Top + (R.Bottom - R.Top - TH) div 2;
  Canvas.TextOut(X, Y, S);
end;

function TMainForm.FitText(const S: string; MaxW: Integer): string;
begin
  Result := S;
  if MaxW <= 0 then
    Exit('');
  while (Length(Result) > 1) and (Canvas.TextWidth(Result) > MaxW) do
    Delete(Result, Length(Result), 1);
  if Result <> S then
  begin
    if Length(Result) > 1 then
      SetLength(Result, Length(Result) - 1);
    Result := Result + '…';
  end;
end;

procedure TMainForm.DrawPill(const R: TRect; const AText: string; AFillColor, ABorderColor, ATextColor: TColor);
var
  DotR: TRect;
begin
  FillRound(R, (R.Bottom - R.Top) div 2, AFillColor, ABorderColor, 1);
  DotR := R4(R.Left + 12, R.Top + (R.Bottom - R.Top - 7) div 2,
    R.Left + 19, R.Top + (R.Bottom - R.Top - 7) div 2 + 7);
  FillRound(DotR, 4, ATextColor, ATextColor, 0);
  DrawTextL(R.Left + 26, R.Top + (R.Bottom - R.Top - 18) div 2, AText, ATextColor, 12, True);
end;

procedure TMainForm.DrawButton(const R: TRect; const ACaption: string; Kind: Integer;
  AEnabled: Boolean; Target: THitTarget);
var
  Fill, Border, Txt: TColor;
  Hover: Boolean;
begin
  Hover := AEnabled and (FHover = Target);
  if not AEnabled then
  begin
    Fill := C_Panel2;
    Border := C_Border;
    Txt := C_Muted;
  end
  else
  begin
    case Kind of
      0: // primary
        begin
          Fill := C_Accent;
          Border := C_Accent;
          Txt := C_OnAccent;
          if Hover then Fill := C_AccentHover;
        end;
      1: // secondary
        begin
          Fill := C_Secondary;
          Border := C_SecondaryBorder;
          Txt := C_Text;
          if Hover then Fill := C_SecondaryHover;
        end;
      3: // danger ghost
        begin
          Fill := C_DangerSoft;
          Border := C_DangerBorder;
          Txt := MakeColor($FFB3B3);
          if Hover then Fill := MakeColor($4B2A39);
        end;
      else // ghost
        begin
          Fill := C_Panel;
          Border := C_Border;
          Txt := C_Muted;
          if Hover then
          begin
            Fill := C_Panel2;
            Txt := C_Text;
          end;
        end;
    end;
  end;
  FillRound(R, 9, Fill, Border, 1);
  DrawTextC(R, ACaption, Txt, 12, Kind = 0);
  if AEnabled then
    AddHit(Target, R);
end;

procedure TMainForm.DrawNavItem(const R: TRect; const ACaption: string; AActive: Boolean;
  Target: THitTarget);
var
  Fill, Border, Txt: TColor;
  BarR: TRect;
begin
  Fill := C_SideBg;
  Border := C_SideBg;
  Txt := C_Muted;
  if AActive then
  begin
    Fill := C_AccentSoft;
    Border := C_AccentBorder;
    Txt := MakeColor($FFD38A);
  end
  else if FHover = Target then
  begin
    Fill := C_Panel;
    Txt := C_Text;
  end;
  if AActive or (FHover = Target) then
    FillRound(R, 9, Fill, Border, 1);
  if AActive then
  begin
    BarR := R4(R.Left, R.Top + 8, R.Left + 4, R.Bottom - 8);
    FillRound(BarR, 2, C_Accent, C_Accent, 0);
  end;
  DrawTextL(R.Left + 14, R.Top + (R.Bottom - R.Top - 20) div 2, ACaption, Txt, 12, AActive);
  AddHit(Target, R);
end;

procedure TMainForm.DrawTitleBar(W: Integer);
var
  R, MinR, CloseR, PillR: TRect;
  StatusText: string;
  Fill, Border, Txt: TColor;
begin
  Canvas.Brush.Style := bsSolid;
  Canvas.Brush.Color := C_TitleBg;
  Canvas.FillRect(0, 0, W, TITLE_H);
  Canvas.Brush.Color := C_Border;
  Canvas.FillRect(0, TITLE_H - 1, W, TITLE_H);

  { Brand mark: navy rounded tile + cyan hub nodes + amber center Z }
  FillRound(R4(14, 8, 42, 36), 8, MakeColor($132B4E), MakeColor($4CC9F0), 1);
  Canvas.Pen.Style := psClear;
  Canvas.Brush.Style := bsSolid;
  Canvas.Brush.Color := MakeColor($4CC9F0);
  Canvas.Ellipse(26, 11, 30, 15);
  Canvas.Ellipse(26, 29, 30, 33);
  Canvas.Ellipse(17, 20, 21, 24);
  Canvas.Ellipse(35, 20, 39, 24);
  Canvas.Brush.Color := C_Accent;
  Canvas.Ellipse(21, 15, 35, 29);
  DrawTextC(R4(21, 15, 35, 29), 'Z', C_OnAccent, 8, True);
  DrawTextL(50, 5, 'Z-AgentHub', C_Text, 13, True);
  DrawTextL(50, 23, 'Application Hub Console', C_Muted, 10, False);

  MinR := R4(W - 76, 0, W - 40, TITLE_H - 1);
  CloseR := R4(W - 40, 0, W, TITLE_H - 1);
  if FHover = htMin then
  begin
    Canvas.Brush.Color := C_Panel2;
    Canvas.FillRect(MinR);
  end;
  if FHover = htClose then
  begin
    Canvas.Brush.Color := MakeColor($7A2D3A);
    Canvas.FillRect(CloseR);
  end;
  DrawTextC(MinR, '—', C_Muted, 12, False);
  DrawTextC(CloseR, '✕', C_Muted, 12, False);
  AddHit(htMin, MinR);
  AddHit(htClose, CloseR);

  if FServiceHealthy then
  begin
    StatusText := '服务健康';
    Fill := C_OkSoft;
    Border := C_OkBorder;
    Txt := MakeColor($9DF0C1);
  end
  else if FServerRunning then
  begin
    StatusText := '服务启动中';
    Fill := C_WarnSoft;
    Border := C_WarnBorder;
    Txt := MakeColor($FFD38A);
  end
  else
  begin
    StatusText := '服务未启动';
    Fill := C_Panel2;
    Border := C_Border;
    Txt := C_Muted;
  end;
  PillR := R4(W - 76 - 12 - 108, 9, W - 76 - 12, 35);
  DrawPill(PillR, StatusText, Fill, Border, Txt);
end;

procedure TMainForm.DrawSidebar(H: Integer);
var
  NavR, R, CardR, QuitR: TRect;
  NavY, BtnY, CardTop: Integer;
  StatusTxt: string;
  StatusCol: TColor;
begin
  Canvas.Brush.Style := bsSolid;
  Canvas.Brush.Color := C_SideBg;
  Canvas.FillRect(0, TITLE_H, SIDEBAR_W, H);
  Canvas.Brush.Color := C_Border;
  Canvas.FillRect(SIDEBAR_W - 1, TITLE_H, SIDEBAR_W, H);

  DrawTextL(20, TITLE_H + 18, '控制台导航', C_Muted, 12, True);

  NavY := TITLE_H + 52;
  NavR := R4(12, NavY, SIDEBAR_W - 12, NavY + 40);
  DrawNavItem(NavR, '▦  总览', FActivePage = 'overview', htNavOverview);
  Inc(NavY, 44);
  NavR := R4(12, NavY, SIDEBAR_W - 12, NavY + 40);
  DrawNavItem(NavR, '◈  智能对话', FActivePage = 'chat', htNavChat);
  Inc(NavY, 44);
  NavR := R4(12, NavY, SIDEBAR_W - 12, NavY + 40);
  DrawNavItem(NavR, '≡  服务日志', FActivePage = 'log', htNavLog);
  Inc(NavY, 44);
  NavR := R4(12, NavY, SIDEBAR_W - 12, NavY + 40);
  DrawNavItem(NavR, '⚙  设置', FActivePage = 'settings', htNavSettings);

  DrawTextL(20, TITLE_H + 244, '服务控制', C_Muted, 12, True);
  BtnY := TITLE_H + 268;
  if FServerRunning then
    R := R4(12, BtnY, SIDEBAR_W - 12, BtnY + 44)
  else
    R := R4(12, BtnY, SIDEBAR_W - 12, BtnY + 44);
  if FServerRunning then
    DrawButton(R, '● 服务运行中', 0, False, htDeploy)
  else
    DrawButton(R, '● 一键部署并启动', 0, True, htDeploy);
  Inc(BtnY, 54);
  DrawButton(R4(12, BtnY, SIDEBAR_W - 12, BtnY + 40), '■ 停止 HTTP 服务', 1,
    FServerRunning, htStop);
  Inc(BtnY, 50);
  DrawButton(R4(12, BtnY, SIDEBAR_W - 12, BtnY + 40), '↗ 打开 Web 控制台', 1,
    True, htOpenWeb);
  Inc(BtnY, 50);
  DrawButton(R4(12, BtnY, SIDEBAR_W - 12, BtnY + 40), '⟳ 刷新状态', 2,
    True, htRefresh);
  Inc(BtnY, 50);
  DrawButton(R4(12, BtnY, SIDEBAR_W - 12, BtnY + 40), '▣ 打开仓库目录', 2,
    True, htOpenRepo);

  CardTop := H - 142;
  CardR := R4(12, CardTop, SIDEBAR_W - 12, CardTop + 84);
  FillRound(CardR, 12, C_Panel2, C_Border, 1);
  DrawTextL(CardR.Left + 14, CardR.Top + 9, '本地服务', C_Muted, 12, False);
  SetFont('Microsoft YaHei UI', 12, False, C_Text);
  DrawTextL(CardR.Left + 14, CardR.Top + 30, FitText(FBaseURL, CardR.Right - CardR.Left - 28),
    C_Text, 12, False);
  if FServiceHealthy then
  begin
    StatusTxt := '● 运行中 · /healthz 健康';
    StatusCol := MakeColor($9DF0C1);
  end
  else if FServerRunning then
  begin
    StatusTxt := '● 启动中 · 等待健康检查';
    StatusCol := MakeColor($FFD38A);
  end
  else
  begin
    StatusTxt := '○ 服务未启动';
    StatusCol := C_Muted;
  end;
  DrawTextL(CardR.Left + 14, CardR.Top + 52, StatusTxt, StatusCol, 12, False);

  QuitR := R4(12, H - 50, SIDEBAR_W - 12, H - 14);
  DrawButton(QuitR, '退出控制台', 3, True, htQuit);
end;

procedure TMainForm.DrawPageHeader(const Title, Subtitle: string; W: Integer);
var
  PillR: TRect;
  Txt: string;
  Fill, Border, TCol: TColor;
begin
  DrawTextL(ContentLeft, TITLE_H + 20, Title, C_Text, 22, True);
  DrawTextL(ContentLeft, TITLE_H + 56, Subtitle, C_Muted, 12, False);
  if FServiceHealthy then
  begin
    Txt := '健康';
    Fill := C_OkSoft;
    Border := C_OkBorder;
    TCol := MakeColor($9DF0C1);
  end
  else if FServerRunning then
  begin
    Txt := '启动中';
    Fill := C_WarnSoft;
    Border := C_WarnBorder;
    TCol := MakeColor($FFD38A);
  end
  else
  begin
    Txt := '未启动';
    Fill := C_Panel2;
    Border := C_Border;
    TCol := C_Muted;
  end;
  PillR := R4(W - PAGE_PAD - 88, TITLE_H + 20, W - PAGE_PAD, TITLE_H + 48);
  DrawPill(PillR, Txt, Fill, Border, TCol);
end;

procedure TMainForm.DrawOverview;
var
  CX, CW, CTop, Gap, CardW, CardH, I, PanelTop, PanelH, PanelW, Y: Integer;
  R, CardR, LeftP, RightP, QuickP, ChipR: TRect;
  StatusVal, ProcVal: string;
  StatusCol: TColor;
  TP: TColor;
  RowLabels: array[0..3] of string;
  RowValues: array[0..3] of string;
  RowColors: array[0..3] of TColor;
begin
  CX := ContentLeft;
  CW := ContentWidth;
  CTop := BODY_TOP;
  Gap := 16;
  CardW := (CW - 3 * Gap) div 4;
  CardH := 116;

  // Four KPI cards
  for I := 0 to 3 do
  begin
    CardR := R4(CX + I * (CardW + Gap), CTop, CX + I * (CardW + Gap) + CardW, CTop + CardH);
    FillRound(CardR, 14, C_Panel, C_Border, 1);
    case I of
      0: begin
        DrawTextL(CardR.Left + 18, CardR.Top + 14, 'Hub 版本', C_Muted, 12, False);
        DrawTextL(CardR.Left + 18, CardR.Top + 44, '1.1.3', C_Text, 24, True);
        DrawTextL(CardR.Left + 18, CardR.Top + 84, 'manifest schema v1', C_Muted, 12, False);
      end;
      1: begin
        DrawTextL(CardR.Left + 18, CardR.Top + 14, 'MCP 目标语言', C_Muted, 12, False);
        DrawTextL(CardR.Left + 18, CardR.Top + 44, '26 / 26', C_Text, 24, True);
        DrawTextL(CardR.Left + 18, CardR.Top + 84, 'pascal_c_to_mcp 覆盖', C_Muted, 12, False);
      end;
      2: begin
        DrawTextL(CardR.Left + 18, CardR.Top + 14, 'HTTP 服务', C_Muted, 12, False);
        if FServiceHealthy then
        begin
          StatusVal := '运行中';
          StatusCol := MakeColor($9DF0C1);
        end
        else if FServerRunning then
        begin
          StatusVal := '启动中';
          StatusCol := MakeColor($FFD38A);
        end
        else
        begin
          StatusVal := '未启动';
          StatusCol := C_Muted;
        end;
        DrawTextL(CardR.Left + 18, CardR.Top + 44, StatusVal, StatusCol, 24, True);
        SetFont('Microsoft YaHei UI', 12, False, C_Muted);
        DrawTextL(CardR.Left + 18, CardR.Top + 84, FitText(FBaseURL, CardW - 36), C_Muted, 12, False);
      end;
      3: begin
        DrawTextL(CardR.Left + 18, CardR.Top + 14, '已注册工具', C_Muted, 12, False);
        DrawTextL(CardR.Left + 18, CardR.Top + 44, '21', C_Text, 24, True);
        DrawTextL(CardR.Left + 18, CardR.Top + 84, '内置 · LingoFuse · MCP', C_Muted, 12, False);
      end;
    end;
  end;

  PanelTop := CTop + CardH + Gap;
  PanelH := 236;
  PanelW := (CW - Gap) div 2;
  LeftP := R4(CX, PanelTop, CX + PanelW, PanelTop + PanelH);
  RightP := R4(CX + PanelW + Gap, PanelTop, CX + CW, PanelTop + PanelH);
  FillRound(LeftP, 14, C_Panel, C_Border, 1);
  FillRound(RightP, 14, C_Panel, C_Border, 1);

  DrawTextL(LeftP.Left + 20, LeftP.Top + 14, '运行状态', C_Text, 14, True);
  RowLabels[0] := '服务地址';
  RowLabels[1] := '进程状态';
  RowLabels[2] := '当前会话';
  RowLabels[3] := '配置文件';
  RowValues[0] := FBaseURL;
  if FServiceHealthy then
  begin
    ProcVal := '运行中 · /healthz 健康';
    TP := MakeColor($9DF0C1);
  end
  else if FServerRunning then
  begin
    ProcVal := '启动中 · 等待健康检查';
    TP := MakeColor($FFD38A);
  end
  else
  begin
    ProcVal := '未启动';
    TP := C_Muted;
  end;
  RowValues[1] := ProcVal;
  if FSessionId = '' then
    RowValues[2] := '尚未创建'
  else
    RowValues[2] := FSessionId;
  RowValues[3] := ExtractFileName(FConfigPath);
  RowColors[0] := C_Text;
  RowColors[1] := TP;
  RowColors[2] := C_Text;
  RowColors[3] := C_Muted;
  Y := LeftP.Top + 54;
  for I := 0 to 3 do
  begin
    DrawTextL(LeftP.Left + 20, Y, RowLabels[I], C_Muted, 12, False);
    SetFont('Microsoft YaHei UI', 12, False, RowColors[I]);
    DrawTextL(LeftP.Left + 120, Y, FitText(RowValues[I], LeftP.Right - 136 - 120), RowColors[I], 12, False);
    Inc(Y, 40);
  end;

  DrawTextL(RightP.Left + 20, RightP.Top + 14, 'MCP 编程语言支持', C_Text, 14, True);
  DrawTextL(RightP.Left + 20, RightP.Top + 38, '来源：LingoFuse-Tools / src / pascal_c_to_mcp', C_Muted, 12, False);
  DrawChips(RightP.Left + 20, RightP.Top + 66, RightP.Right - RightP.Left - 40);

  QuickP := R4(CX, PanelTop + PanelH + Gap, CX + CW, ClientHeight - PAGE_PAD);
  FillRound(QuickP, 14, C_Panel, C_Border, 1);
  DrawTextL(QuickP.Left + 20, QuickP.Top + 14, '快速开始', C_Text, 14, True);
  DrawTextL(QuickP.Left + 104, QuickP.Top + 16, '从部署到对话只需四步', C_Muted, 12, False);
  Y := QuickP.Top + 52;
  for I := 0 to 3 do
  begin
    R := R4(QuickP.Left + 20, Y, QuickP.Left + 42, Y + 22);
    FillRound(R, 11, C_AccentSoft, C_AccentBorder, 1);
    DrawTextC(R, IntToStr(I + 1), MakeColor($FFD38A), 11, True);
    case I of
      0: begin
        DrawTextL(QuickP.Left + 54, Y - 2, '一键部署并启动', C_Text, 12, True);
        DrawTextL(QuickP.Left + 54, Y + 18, '自动检查配置、启动本地 HTTP 服务并等待健康检查。', C_Muted, 12, False);
      end;
      1: begin
        DrawTextL(QuickP.Left + 54, Y - 2, '智能对话', C_Text, 12, True);
        DrawTextL(QuickP.Left + 54, Y + 18, '进入对话页发送消息，桌面端自动创建会话并轮询任务。', C_Muted, 12, False);
      end;
      2: begin
        DrawTextL(QuickP.Left + 54, Y - 2, '服务日志 / 设置', C_Text, 12, True);
        DrawTextL(QuickP.Left + 54, Y + 18, '实时查看运行输出，修改 z_agenthub.json 后保存并应用。', C_Muted, 12, False);
      end;
      3: begin
        DrawTextL(QuickP.Left + 54, Y - 2, '打开 Web 控制台', C_Text, 12, True);
        DrawTextL(QuickP.Left + 54, Y + 18, '服务运行后可在浏览器打开完整 Web 管理后台。', C_Muted, 12, False);
      end;
    end;
    Inc(Y, 48);
  end;
end;

procedure TMainForm.DrawChips(X, Y, MaxW: Integer);
var
  I, CW, CH, GapX, GapY, CurX, CurY: Integer;
  R: TRect;
begin
  GapX := 6;
  GapY := 6;
  CH := 26;
  CurX := X;
  CurY := Y;
  for I := 0 to High(LANGS) do
  begin
    SetFont('Microsoft YaHei UI', 12, False, C_Text);
    CW := Canvas.TextWidth(LANGS[I]) + 18;
    if CurX + CW > X + MaxW then
    begin
      CurX := X;
      Inc(CurY, CH + GapY);
    end;
    R := R4(CurX, CurY, CurX + CW, CurY + CH);
    FillRound(R, 8, C_Panel2, C_Border, 1);
    DrawTextC(R, LANGS[I], C_Text, 12, False);
    Inc(CurX, CW + GapX);
  end;
end;

procedure TMainForm.DrawChatPage;
var
  CX, CW, CTop, Bottom, StatusTop, InputTop, InputH: Integer;
  R, SendR, NewR, InputR: TRect;
  StatusTxt: string;
begin
  CX := ContentLeft;
  CW := ContentWidth;
  CTop := BODY_TOP;
  Bottom := ClientHeight - PAGE_PAD;
  R := R4(CX, CTop, CX + CW, Bottom);
  FillRound(R, 14, C_Panel, C_Border, 1);
  DrawTextL(CX + 20, CTop + 14, '对话记录', C_Text, 14, True);
  if FSessionId <> '' then
    DrawTextL(CX + 112, CTop + 16, FitText('会话 ' + FSessionId, 280), C_Muted, 12, False)
  else
    DrawTextL(CX + 112, CTop + 16, '发送消息时自动创建会话', C_Muted, 12, False);

  NewR := R4(CX + CW - 20 - 96, CTop + 10, CX + CW - 20, CTop + 40);
  DrawButton(NewR, '新会话', 1, btnNewSession.Enabled, htNewSession);

  InputH := 78;
  InputTop := Bottom - 16 - InputH;
  StatusTop := InputTop - 28;
  StatusTxt := lblChatStatus.Caption;
  SetFont('Microsoft YaHei UI', 12, False, C_Muted);
  DrawTextL(CX + 20, StatusTop, FitText(StatusTxt, CW - 40), C_Muted, 12, False);

  InputR := R4(CX + 16, InputTop, CX + CW - 16 - 116, InputTop + InputH);
  FillRound(InputR, 10, C_InputBg, C_Border, 1);
  SendR := R4(CX + CW - 16 - 108, InputTop, CX + CW - 16, InputTop + InputH);
  DrawButton(SendR, '发送', 0, btnSend.Enabled, htSend);
end;

procedure TMainForm.DrawLogPage;
var
  CX, CW, CTop, Bottom: Integer;
  R: TRect;
begin
  CX := ContentLeft;
  CW := ContentWidth;
  CTop := BODY_TOP;
  Bottom := ClientHeight - PAGE_PAD;
  R := R4(CX, CTop, CX + CW, Bottom);
  FillRound(R, 14, C_Panel, C_Border, 1);
  DrawTextL(CX + 20, CTop + 14, '实时输出', C_Text, 14, True);
  DrawTextL(CX + 116, CTop + 16, '控制台事件与本地服务 stdout / stderr', C_Muted, 12, False);
end;

procedure TMainForm.DrawSettingsPage;
var
  CX, CW, CTop, Bottom: Integer;
  R, SaveR, ReloadR: TRect;
begin
  CX := ContentLeft;
  CW := ContentWidth;
  CTop := BODY_TOP;
  Bottom := ClientHeight - PAGE_PAD;
  R := R4(CX, CTop, CX + CW, Bottom);
  FillRound(R, 14, C_Panel, C_Border, 1);
  DrawTextL(CX + 20, CTop + 14, '运行配置', C_Text, 14, True);
  DrawTextL(CX + 112, CTop + 16, 'z_agenthub.json · 修改后保存并应用', C_Muted, 12, False);

  SaveR := R4(CX + 16, Bottom - 58, CX + 16 + 190, Bottom - 18);
  ReloadR := R4(CX + 222, Bottom - 58, CX + 222 + 190, Bottom - 18);
  DrawButton(SaveR, '保存并应用配置', 0, btnSaveConfig.Enabled, htSaveConfig);
  DrawButton(ReloadR, '重新载入配置文件', 1, btnReloadConfig.Enabled, htReloadConfig);
  SetFont('Microsoft YaHei UI', 12, False, C_Muted);
  DrawTextL(CX + 428, Bottom - 52, FitText(lblSettingsStatus.Caption, CW - 428 - 20), C_Muted, 12, False);
end;

procedure TMainForm.UpdateMemoVisibility;
  procedure SyncWin(C: TWinControl; AVisible: Boolean);
  begin
    {$IFDEF MSWINDOWS}
    if C.HandleAllocated then
    begin
      if AVisible then
        ShowWindow(C.Handle, SW_SHOW)
      else
        ShowWindow(C.Handle, SW_HIDE);
    end;
    {$ENDIF}
  end;
begin
  if not FInitialized then
    Exit;
  ChatMemo.Visible := FActivePage = 'chat';
  InputMemo.Visible := FActivePage = 'chat';
  LogMemo.Visible := FActivePage = 'log';
  SettingsMemo.Visible := FActivePage = 'settings';
  {$IFDEF MSWINDOWS}
  StyleDarkScroll(ChatMemo);
  StyleDarkScroll(InputMemo);
  StyleDarkScroll(LogMemo);
  StyleDarkScroll(SettingsMemo);
  {$ENDIF}
  SyncWin(ChatMemo, ChatMemo.Visible);
  SyncWin(InputMemo, InputMemo.Visible);
  SyncWin(LogMemo, LogMemo.Visible);
  SyncWin(SettingsMemo, SettingsMemo.Visible);
end;

procedure TMainForm.FormActivate(Sender: TObject);
begin
  if FInitialized then
    UpdateMemoVisibility;
end;

procedure TMainForm.UpdateMemoLayout;
var
  CX, CW, CTop, Bottom, StatusTop, InputTop, InputH: Integer;
begin
  if not FInitialized then
    Exit;
  CX := ContentLeft;
  CW := ContentWidth;
  CTop := BODY_TOP;
  Bottom := ClientHeight - PAGE_PAD;
  if FActivePage = 'chat' then
  begin
    InputH := 78;
    InputTop := Bottom - 16 - InputH;
    StatusTop := InputTop - 28;
    ChatMemo.SetBounds(CX + 16, CTop + 52, CW - 32, StatusTop - 8 - (CTop + 52));
    InputMemo.SetBounds(CX + 26, InputTop + 10, CW - 32 - 116 - 20, InputH - 20);
  end
  else if FActivePage = 'log' then
  begin
    LogMemo.SetBounds(CX + 16, CTop + 52, CW - 32, (Bottom - 16) - (CTop + 52));
  end
  else if FActivePage = 'settings' then
  begin
    SettingsMemo.SetBounds(CX + 16, CTop + 52, CW - 32, (Bottom - 78) - (CTop + 52));
  end;
end;

procedure TMainForm.FormPaint(Sender: TObject);
var
  W, H: Integer;
begin
  if not FInitialized then
    Exit;
  W := ClientWidth;
  H := ClientHeight;
  FHitCount := 0;

  Canvas.Brush.Style := bsSolid;
  Canvas.Brush.Color := C_Bg;
  Canvas.FillRect(0, 0, W, H);

  DrawTitleBar(W);
  DrawSidebar(H);

  if FActivePage = 'overview' then
  begin
    DrawPageHeader('总览', '本地中枢状态与快速入口 · Z-AgentHub 1.1.3', W);
    DrawOverview;
  end
  else if FActivePage = 'chat' then
  begin
    DrawPageHeader('智能对话', '通过 Hub 会话 API 与智能体实时对话 · 会话自动创建与任务轮询', W);
    DrawChatPage;
  end
  else if FActivePage = 'log' then
  begin
    DrawPageHeader('服务日志', '实时显示控制台事件与本地 HTTP 服务输出', W);
    DrawLogPage;
  end
  else if FActivePage = 'settings' then
  begin
    DrawPageHeader('运行设置', '编辑 z_agenthub.json，保存后自动重载运行时配置', W);
    DrawSettingsPage;
  end;

  // Draw input/memo frames on top of the card backgrounds (memos themselves
  // are native LCL children placed by UpdateMemoLayout).
  if FActivePage = 'chat' then
  begin
    // Status line and send button are re-added after memos occupy their area;
    // hit testing uses registered rects from DrawChatPage.
  end;
end;

procedure TMainForm.FormResize(Sender: TObject);
begin
  if not FInitialized then
    Exit;
  UpdateMemoLayout;
  Invalidate;
end;

procedure TMainForm.FormMouseMove(Sender: TObject; Shift: TShiftState; X, Y: Integer);
var
  T: THitTarget;
begin
  T := HitAt(X, Y);
  if T <> FHover then
  begin
    FHover := T;
    if T <> htNone then
      Cursor := crHandPoint
    else
      Cursor := crDefault;
    Invalidate;
  end;
end;

procedure TMainForm.FormMouseDown(Sender: TObject; Button: TMouseButton; Shift: TShiftState; X, Y: Integer);
var
  T: THitTarget;
begin
  if Button <> mbLeft then
    Exit;
  T := HitAt(X, Y);
  if T <> htNone then
  begin
    HandleHit(T);
    Exit;
  end;
  if Y < TITLE_H then
  begin
    {$IFDEF MSWINDOWS}
    ReleaseCapture;
    SendMessage(Handle, WM_NCLBUTTONDOWN, HTCAPTION, 0);
    {$ENDIF}
  end;
end;

procedure TMainForm.FormMouseLeave(Sender: TObject);
begin
  if FHover <> htNone then
  begin
    FHover := htNone;
    Cursor := crDefault;
    Invalidate;
  end;
end;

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
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.SelectPage(const Page: string);
begin
  FActivePage := Page;
  UpdateMemoVisibility;
  UpdateMemoLayout;
  if Page = 'overview' then
    RefreshOverview
  else if Page = 'chat' then
  begin
    if not FServerRunning then
      lblChatStatus.Caption := '就绪：请先切到“总览”一键部署并启动服务'
    else
      lblChatStatus.Caption := '服务已连接：' + FBaseURL;
  end
  else if Page = 'log' then
  begin
    LogMemo.SelStart := Length(LogMemo.Text);
    LogMemo.SelLength := 0;
  end
  else if Page = 'settings' then
  begin
    LoadConfigToEditor;
  end;
  Invalidate;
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
  UpdateMemoVisibility;
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.RefreshOverview;
begin
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.LoadWikiSettings;
var
  SL: TStringList;
  CfgText, Base: string;
begin
  FWikiEnabled := False;
  FWikiBaseURL := '';
  if not FileExists(FConfigPath) then
    Exit;
  SL := TStringList.Create;
  try
    try
      SL.LoadFromFile(FConfigPath);
    except
      Exit;
    end;
    CfgText := SL.Text;
  finally
    SL.Free;
  end;
  FWikiEnabled := JsonGetBool(CfgText, 'rag.weaver.wiki_enabled', False);
  if not FWikiEnabled then
    FWikiEnabled := JsonGetBool(CfgText, 'weaver.wiki_enabled', False);
  Base := Trim(JsonGetString(CfgText, 'rag.weaver.wiki_base_url'));
  if Base = '' then
    Base := Trim(JsonGetString(CfgText, 'weaver.wiki_base_url'));
  while Copy(Base, Length(Base), 1) = '/' do
    Delete(Base, Length(Base), 1);
  FWikiBaseURL := Base;
end;

function TMainForm.WikiHealthy: Boolean;
var
  Body, Err: string;
  Code: Integer;
begin
  Result := False;
  if FWikiBaseURL = '' then
    Exit;
  try
    if HttpRequest('GET', FWikiBaseURL + '/api/health', '', '', Body, Code, Err) then
      Result := (Code = 200) and (Pos('"ok"', Body) > 0);
  except
    Result := False;
  end;
end;

function TMainForm.FindWikiScript: string;
var
  C, Sibling: string;
begin
  C := SysUtils.GetEnvironmentVariable('Z_AGENTHUB_WIKI_SCRIPT');
  if (C <> '') and FileExists(C) then
    Exit(C);
  C := JoinPath(JoinPath(JoinPath(FRepoRoot, 'wiki'), 'app'), 'wiki_lf_service.py');
  if FileExists(C) then
    Exit(C);
  C := JoinPath(JoinPath(FRepoRoot, 'wiki'), 'wiki_lf_service.py');
  if FileExists(C) then
    Exit(C);
  Sibling := JoinPath(ExtractFileDir(FRepoRoot), 'zWiki-LF');
  C := JoinPath(Sibling, 'wiki_lf_service.py');
  if FileExists(C) then
    Exit(C);
  Result := '';
end;

function TMainForm.FindWikiPython: string;
var
  C, Sibling: string;
begin
  C := SysUtils.GetEnvironmentVariable('Z_AGENTHUB_WIKI_PYTHON');
  if (C <> '') and FileExists(C) then
    Exit(C);
  C := JoinPath(JoinPath(FRepoRoot, 'python'), 'python.exe');
  if FileExists(C) then
    Exit(C);
  Sibling := JoinPath(ExtractFileDir(FRepoRoot), 'zWiki-LF');
  C := JoinPath(JoinPath(JoinPath(JoinPath(JoinPath(Sibling, 'installer'), 'stage'), 'payload'), 'runtime\python'), 'python.exe');
  if FileExists(C) then
    Exit(C);
  if (FPythonExe <> '') and FileExists(FPythonExe) then
    Exit(FPythonExe);
  Result := '';
end;

function TMainForm.FindWikiConfig: string;
var
  C, Sibling: string;
begin
  C := SysUtils.GetEnvironmentVariable('Z_AGENTHUB_WIKI_CONFIG');
  if (C <> '') and FileExists(C) then
    Exit(C);
  C := JoinPath(JoinPath(FRepoRoot, 'config'), 'wiki-service.json');
  if FileExists(C) then
    Exit(C);
  C := JoinPath(JoinPath(JoinPath(JoinPath(FRepoRoot, 'wiki'), 'app'), 'config'), 'service.json');
  if FileExists(C) then
    Exit(C);
  Sibling := JoinPath(ExtractFileDir(FRepoRoot), 'zWiki-LF');
  C := JoinPath(JoinPath(Sibling, 'config'), 'service.json');
  if FileExists(C) then
    Exit(C);
  Result := '';
end;

procedure TMainForm.StartWikiIfNeeded;
var
  ScriptPath, ConfigPath, WikiPy: string;
  I: Integer;
begin
  LoadWikiSettings;
  if not FWikiEnabled then
  begin
    WLog('Wiki 联动未启用，跳过 zWiki-LF 自动启动。');
    Exit;
  end;
  if FWikiBaseURL = '' then
  begin
    WLog('Wiki 联动已启用但未配置 wiki_base_url，跳过自动启动。');
    Exit;
  end;
  if WikiHealthy then
  begin
    WLog('zWiki-LF 服务已在运行：' + FWikiBaseURL);
    Exit;
  end;
  ScriptPath := FindWikiScript;
  if ScriptPath = '' then
  begin
    WLog('未找到 zWiki-LF 服务脚本，跳过自动启动（可查看“系统诊断”）。');
    Exit;
  end;
  WikiPy := FindWikiPython;
  if WikiPy = '' then
  begin
    WLog('未找到 zWiki-LF 运行环境，跳过自动启动。');
    Exit;
  end;
  ConfigPath := FindWikiConfig;
  FWikiProc := TProcess.Create(nil);
  try
    FWikiProc.Executable := WikiPy;
    FWikiProc.CurrentDirectory := ExtractFileDir(ScriptPath);
    FWikiProc.Parameters.Add('-X');
    FWikiProc.Parameters.Add('utf8');
    FWikiProc.Parameters.Add(ScriptPath);
    if ConfigPath <> '' then
    begin
      FWikiProc.Parameters.Add('--config');
      FWikiProc.Parameters.Add(ConfigPath);
    end;
    FWikiProc.Options := [poNoConsole];
    FWikiProc.Execute;
    FWikiStartedByUs := True;
    WLog('已启动 zWiki-LF Wiki 服务，等待就绪…');
    for I := 1 to 24 do
    begin
      Sleep(250);
      Application.ProcessMessages;
      if (FWikiProc = nil) or (not FWikiProc.Running) then
        Break;
      if WikiHealthy then
        Break;
    end;
    if WikiHealthy then
      WLog('zWiki-LF Wiki 已就绪：' + FWikiBaseURL)
    else
      WLog('zWiki-LF Wiki 尚未就绪，可稍后查看诊断报告或 Wiki 日志。');
  except
    on E: Exception do
    begin
      WLog('启动 zWiki-LF 失败：' + E.Message);
      if FWikiProc <> nil then
      begin
        FWikiProc.Free;
        FWikiProc := nil;
      end;
      FWikiStartedByUs := False;
    end;
  end;
end;

procedure TMainForm.StopWiki;
var
  I: Integer;
begin
  if FWikiStartedByUs and (FWikiProc <> nil) then
  begin
    try
      if FWikiProc.Running then
      begin
        WLog('正在停止 zWiki-LF Wiki 服务…');
        FWikiProc.Terminate(0);
        I := 0;
        while FWikiProc.Running and (I < 40) do
        begin
          Sleep(50);
          Application.ProcessMessages;
          Inc(I);
        end;
      end;
    except
    end;
    FWikiProc.Free;
    FWikiProc := nil;
  end;
  FWikiStartedByUs := False;
end;

procedure TMainForm.StopServer;
var
  I: Integer;
  Chunk: string;
begin
  TimerServer.Enabled := False;
  StopWiki;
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
    WLog('部署失败：未找到 src\hub_server.py');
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
  WLog('检查配置：' + ExtractFileName(FConfigPath));
  lblSettingsStatus.Caption := '正在检查配置…';
  Application.ProcessMessages;
  StartWikiIfNeeded;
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
    if SysUtils.GetEnvironmentVariable('Z_AGENTHUB_OPEN_CONSOLE') = '1' then
    begin
      Detail := FBaseURL + '/#token=' + EncodeUrlPart(FToken);
      if SysUtils.GetEnvironmentVariable('Z_AGENTHUB_CONSOLE_VIEW') <> '' then
        Detail := Detail + '&view=' + EncodeUrlPart(SysUtils.GetEnvironmentVariable('Z_AGENTHUB_CONSOLE_VIEW'));
      WLog('自动打开 Web 控制台。');
      if not OpenURL(Detail) then
        WLog('无法自动打开浏览器，请手动访问：' + FBaseURL + '/');
    end;
  end
  else
  begin
    WLog('健康检查暂未返回成功，服务进程仍在运行，请稍候观察日志。');
    lblSettingsStatus.Caption := '服务启动中：' + FBaseURL;
  end;
  TimerServer.Enabled := True;
  UpdateButtons;
  RefreshOverview;
  if FInitialized then
    Invalidate;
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
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.FormShow(Sender: TObject);
begin
  if FShowEntered then
    Exit;
  FShowEntered := True;
  InitTheme;
  FRepoRoot := FindRepoRoot(ExtractFileDir(ParamStr(0)));
  FPythonExe := FindPythonExe;
  FConfigPath := JoinPath(FRepoRoot, 'z_agenthub.json');
  FServerProc := nil;
  FServerRunning := False;
  FServiceHealthy := False;
  FWikiProc := nil;
  FWikiStartedByUs := False;
  FWikiEnabled := False;
  FWikiBaseURL := '';
  FAutoStartPending := SysUtils.GetEnvironmentVariable('Z_AGENTHUB_AUTOSTART') = '1';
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
  FActivePage := 'overview';
  FHover := htNone;
  FHitCount := 0;
  FInitialized := False;

  BorderStyle := bsNone;
  Width := 1280;
  Height := 840;
  Position := poScreenCenter;
  Color := C_Bg;
  DoubleBuffered := True;

  // Keep the designer-produced form and native memo/edit controls as the
  // form skeleton and native text inputs. All visual chrome is painted by
  // FormPaint so no LCL controls are created in code.
  ChatMemo.Parent := Self;
  InputMemo.Parent := Self;
  LogMemo.Parent := Self;
  SettingsMemo.Parent := Self;

  HeaderPanel.Visible := False;
  SidePanel.Visible := False;
  PageOverview.Visible := False;
  PageChat.Visible := False;
  PageLog.Visible := False;
  PageSettings.Visible := False;
  MemoOverview.Visible := False;
  lblChatStatus.Visible := False;
  lblSettingsStatus.Visible := False;

  btnNavOverview.Visible := False;
  btnNavChat.Visible := False;
  btnNavLog.Visible := False;
  btnNavSettings.Visible := False;
  btnDeployStart.Visible := False;
  btnStop.Visible := False;
  btnOpenWeb.Visible := False;
  btnRefresh.Visible := False;
  btnOpenRepo.Visible := False;
  btnQuit.Visible := False;
  btnSend.Visible := False;
  btnNewSession.Visible := False;
  btnSaveConfig.Visible := False;
  btnReloadConfig.Visible := False;

  ChatMemo.Clear;
  InputMemo.Clear;
  LogMemo.Clear;
  SettingsMemo.Clear;
  ChatMemo.BorderStyle := bsNone;
  ChatMemo.ReadOnly := True;
  ChatMemo.ScrollBars := ssAutoVertical;
  ChatMemo.WordWrap := True;
  ChatMemo.Color := C_InputBg;
  ChatMemo.Font.Name := 'Microsoft YaHei UI';
  ChatMemo.Font.Size := 12;
  ChatMemo.Font.Quality := fqClearType;
  ChatMemo.Font.Color := C_Text;
  ChatMemo.Anchors := [];

  InputMemo.BorderStyle := bsNone;
  InputMemo.WordWrap := True;
  InputMemo.ScrollBars := ssNone;
  InputMemo.Color := C_InputBg;
  InputMemo.Font.Name := 'Microsoft YaHei UI';
  InputMemo.Font.Size := 12;
  InputMemo.Font.Quality := fqClearType;
  InputMemo.Font.Color := C_Text;
  InputMemo.Anchors := [];

  LogMemo.BorderStyle := bsNone;
  LogMemo.ReadOnly := True;
  LogMemo.WordWrap := False;
  LogMemo.ScrollBars := ssAutoBoth;
  LogMemo.Color := MakeColor($0A1424);
  LogMemo.Font.Name := 'Consolas';
  LogMemo.Font.Size := 12;
  LogMemo.Font.Color := MakeColor($DCE4F0);
  LogMemo.Anchors := [];

  SettingsMemo.BorderStyle := bsNone;
  SettingsMemo.WordWrap := False;
  SettingsMemo.ScrollBars := ssAutoBoth;
  SettingsMemo.Color := C_InputBg;
  SettingsMemo.Font.Name := 'Consolas';
  SettingsMemo.Font.Size := 12;
  SettingsMemo.Font.Color := C_Text;
  SettingsMemo.Anchors := [];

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

  OnPaint := @FormPaint;
  OnResize := @FormResize;
  OnMouseMove := @FormMouseMove;
  OnMouseDown := @FormMouseDown;
  OnMouseLeave := @FormMouseLeave;
  OnActivate := @FormActivate;

  FInitialized := True;
  ReloadRuntimeConfig;
  LoadConfigToEditor;
  UpdateButtons;
  SelectPage('overview');
  WLog('桌面控制台已启动。');
  WLog('仓库：.');
  WLog('Python：' + ExtractFileName(FPythonExe));
  WLog('配置：' + ExtractFileName(FConfigPath));
  WLog('服务目标：' + FBaseURL);
  TimerServer.Enabled := True;
  TimerChat.Enabled := True;
  Invalidate;
  UpdateMemoVisibility;
  FShowEntered := False;
end;

procedure TMainForm.FormClose(Sender: TObject; var CloseAction: TCloseAction);
begin
  TimerServer.Enabled := False;
  TimerChat.Enabled := False;
  StopWiki;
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
  if FInitialized then
    Invalidate;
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
    if FInitialized then
      Invalidate;
    Exit;
  end;
  if not (FServerRunning and IsServerHealthy) then
  begin
    lblChatStatus.Caption := '服务未就绪：请先在“概览”点击“一键部署并启动”';
    if FInitialized then
      Invalidate;
    Exit;
  end;
  InputMemo.Clear;
  DisplayMsg := StringReplace(Msg, #13#10, #10, [rfReplaceAll]);
  ChatMemo.Lines.Add('【你】 ' + FormatDateTime('hh:nn:ss', Now));
  ChatMemo.Lines.Add(DisplayMsg);
  ChatMemo.Lines.Add('');
  lblChatStatus.Caption := '正在创建会话并提交消息…';
  if FInitialized then
    Invalidate;
  Application.ProcessMessages;
  if FSessionId = '' then
  begin
    if not CreateSession(FBaseURL, FToken, AGENT_DEFAULT, Sid, Err) then
    begin
      ChatMemo.Lines.Add('【错误】 ' + Err);
      ChatMemo.Lines.Add('');
      lblChatStatus.Caption := '创建会话失败：' + Err;
      WLog('创建会话失败：' + Err);
      if FInitialized then
        Invalidate;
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
    if FInitialized then
      Invalidate;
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
  if FInitialized then
    Invalidate;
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
    if FInitialized then
      Invalidate;
    Exit;
  end;
  if not CreateSession(FBaseURL, FToken, AGENT_DEFAULT, Sid, Err) then
  begin
    lblChatStatus.Caption := '创建会话失败：' + Err;
    if FInitialized then
      Invalidate;
    Exit;
  end;
  FSessionId := Sid;
  ChatMemo.Clear;
  lblChatStatus.Caption := '新会话已创建：' + FSessionId;
  WLog('已创建新会话：' + FSessionId);
  if FInitialized then
    Invalidate;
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
  WLog('配置文件已保存：' + ExtractFileName(FConfigPath));
  RefreshOverview;
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.btnReloadConfigClick(Sender: TObject);
begin
  LoadConfigToEditor;
  WLog('已重新载入配置：' + ExtractFileName(FConfigPath));
  RefreshOverview;
  if FInitialized then
    Invalidate;
end;

procedure TMainForm.TimerServerTimer(Sender: TObject);
var
  WasRunning: Boolean;
begin
  if FAutoStartPending then
  begin
    FAutoStartPending := False;
    StartServerAndWait;
    Exit;
  end;
  UpdateMemoVisibility;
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
      if FActivePage = 'overview' then
        RefreshOverview;
      Invalidate;
      Exit;
    end;
    Inc(FServerTick);
    if (FServerTick mod 3) = 1 then
    begin
      FServiceHealthy := IsServerHealthy;
      if (FActivePage = 'overview') and ((FServerTick mod 9) = 1) then
        RefreshOverview;
      if FInitialized then
        Invalidate;
    end;
  end
  else
  begin
    if WasRunning then
    begin
      UpdateButtons;
      if FInitialized then
        Invalidate;
    end;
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
    if FInitialized then
      Invalidate;
    Exit;
  end;
  try
    if not FetchTask(FBaseURL, FToken, FPendingTaskId, Info, Err) then
    begin
      lblChatStatus.Caption := '轮询任务失败（稍后重试）：' + Err;
      if FInitialized then
        Invalidate;
      Exit;
    end;
  except
    on E: Exception do
    begin
      lblChatStatus.Caption := '轮询任务异常：' + E.Message;
      if FInitialized then
        Invalidate;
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
    if FInitialized then
      Invalidate;
  end;
end;

end.