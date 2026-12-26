unit ZSearch.Main;

{ ZSearch Studio main window: search bar, engine plugin checklist, feedback filter bar,
  result grid, AI answer / detail / log tabs, action bar, and the auto-run / smoke support
  used by command-line verification and real screenshot capture. }

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Math, Types, Windows, Graphics, Forms, Controls, StdCtrls, ExtCtrls, Grids,
  ComCtrls, CheckLst, Dialogs, Clipbrd, ShellAPI, LazUTF8,
  ZSearch.Types, ZSearch.Http, ZSearch.Text, ZSearch.Engines, ZSearch.Llm, ZSearch.Filter,
  ZSearch.Pipeline, ZSearch.Theme, ZSearch.SettingsForm;

type
  TSearchMainForm = class(TForm)
    HeaderPanel: TPanel;
    LblBrand: TLabel;
    LblTagline: TLabel;
    BtnTheme: TButton;
    BtnSettings: TButton;
    BtnGuide: TButton;
    SearchPanel: TPanel;
    LblQuery: TLabel;
    EditQuery: TEdit;
    BtnSearch: TButton;
    BtnStop: TButton;
    LblIntent: TLabel;
    ComboIntent: TComboBox;
    LblSite: TLabel;
    EditSite: TEdit;
    LblProvider: TLabel;
    ComboProvider: TComboBox;
    LblShortcut: TLabel;
    EngineBar: TPanel;
    LblEngines: TLabel;
    ChkListEngines: TCheckListBox;
    BtnAllEngines: TButton;
    BtnNoEngines: TButton;
    FilterBar: TPanel;
    LblInclude: TLabel;
    EditInclude: TEdit;
    LblExclude: TLabel;
    EditExclude: TEdit;
    LblMinScore: TLabel;
    ComboMinScore: TComboBox;
    LblFetchTopN: TLabel;
    ComboFetchTopN: TComboBox;
    ChkAiFilter: TCheckBox;
    ChkFeedback: TCheckBox;
    BtnRefilter: TButton;
    LblFilterStatus: TLabel;
    LblFilterHint: TLabel;
    GridResults: TStringGrid;
    MainPages: TPageControl;
    TabAnswer: TTabSheet;
    MemoAnswer: TMemo;
    TabDetail: TTabSheet;
    MemoDetail: TMemo;
    TabLog: TTabSheet;
    MemoLog: TMemo;
    BottomPanel: TPanel;
    BtnOpenUrl: TButton;
    BtnCopyUrl: TButton;
    BtnCopyMagnet: TButton;
    BtnUp: TButton;
    BtnDown: TButton;
    BtnExport: TButton;
    LblPhase: TLabel;
    ProgressSearch: TProgressBar;
    TabBar: TPanel;
    LblTabAnswer: TLabel;
    LblTabDetail: TLabel;
    LblTabLog: TLabel;
    StatusMain: TPanel;
    ExportDialog: TSaveDialog;
    procedure MainPagesChange(Sender: TObject);
    procedure TabLabelClick(Sender: TObject);
    procedure FormCreate(Sender: TObject);
    procedure FormShow(Sender: TObject);
    procedure FormCloseQuery(Sender: TObject; var CanClose: Boolean);
    procedure BtnThemeClick(Sender: TObject);
    procedure BtnSettingsClick(Sender: TObject);
    procedure BtnGuideClick(Sender: TObject);
    procedure BtnSearchClick(Sender: TObject);
    procedure BtnStopClick(Sender: TObject);
    procedure ComboIntentChange(Sender: TObject);
    procedure ComboProviderChange(Sender: TObject);
    procedure FilterControlChange(Sender: TObject);
    procedure BtnAllEnginesClick(Sender: TObject);
    procedure BtnNoEnginesClick(Sender: TObject);
    procedure BtnRefilterClick(Sender: TObject);
    procedure GridResultsClick(Sender: TObject);
    procedure GridResultsDblClick(Sender: TObject);
    procedure GridResultsKeyUp(Sender: TObject; var Key: Word; Shift: TShiftState);
    procedure GridResultsDrawCell(Sender: TObject; ACol, ARow: Integer; Rect: TRect;
      State: TGridDrawState);
    procedure BtnOpenUrlClick(Sender: TObject);
    procedure BtnCopyUrlClick(Sender: TObject);
    procedure BtnCopyMagnetClick(Sender: TObject);
    procedure BtnUpClick(Sender: TObject);
    procedure BtnDownClick(Sender: TObject);
    procedure BtnExportClick(Sender: TObject);
  private
    FCfg: TSearchConfig;
    FPipeline: TSearchPipeline;
    FTimer: TTimer;
    FStatus: TSearchStatus;
    FShown: TSearchItemArray;
    FRawItems: TSearchItemArray;
    FRawQuery: string;
    FLastQuery: string;
    FRawIntentIdx: Integer;
    FLastLogCount: Integer;
    FHasResult: Boolean;
    FSyncingUi: Boolean;
    FShownOnce: Boolean;
    FAutoQuery: string;
    FShotPath: string;
    FAutoTheme: string;
    FAutoTab: string;
    FAutoExitCode: Integer;
    FCapturing: Boolean;
    FSmokeChecks: TStringList;
    FSmokeMode: Boolean;
    procedure DoFeedback(const Verdict: string);
    procedure InitCombos;
    procedure LoadEnginesToUi;
    procedure SyncCfgFromUi;
    procedure ApplyThemeNow;
    procedure UpdateThemeUi;
    procedure UpdateTabUi;
    procedure StartSearch(const Query: string);
    procedure PollTimer(Sender: TObject);
    procedure FinishSearch(const St: TSearchStatus);
    procedure AutoCaptureIfNeeded;
    procedure FillGrid(const Items: TSearchItemArray);
    procedure UpdateDetail(Idx: Integer);
    procedure DoRefilter;
    function SelectedItemIndex: Integer;
    function SelectedItem(out It: TSearchItem): Boolean;
    function BuildReport: string;
    procedure CaptureClient(const FileName: string);
    procedure CheckMark(const Cond: Boolean; const AName: string);
  public
    procedure StartAutoRun(const Query, ShotPath, Theme, TabName: string);
    procedure SetTheme(const ATheme: string);
    procedure LoadDemoData;
    function RunSmokeChecks(out Checks: TStringArray; out AllOk: Boolean): Boolean;
    procedure CaptureTo(const FileName: string);
    property AutoExitCode: Integer read FAutoExitCode;
  end;

var
  MainForm: TSearchMainForm;

implementation

{$R *.lfm}

const
  SHORT_ENGINE_LABELS: array[0..10] of string = (
    '必应 bing', '360搜索', '夸克', '百度',
    'DuckDuckGo', 'GitHub', 'arXiv',
    'Hacker News', 'Stack Overflow',
    'LimeTorrents', '磁力镜像');

{ ------------------------------------------------------------------ helpers }

procedure TSearchMainForm.CheckMark(const Cond: Boolean; const AName: string);
begin
  if Cond then FSmokeChecks.Add('PASS ' + AName)
  else FSmokeChecks.Add('FAIL ' + AName);
end;

procedure TSearchMainForm.InitCombos;
var
  I, Sel: Integer;
  s: string;
begin
  FSyncingUi := True;
  try
    ComboIntent.Items.Clear;
    for I := 0 to INTENT_COUNT - 1 do
      ComboIntent.Items.Add(IntentLabels[I]);
    ComboIntent.ItemIndex := 0;

    ComboProvider.Items.Clear;
    ComboProvider.Items.Add(ProviderName(mpLocal));
    ComboProvider.Items.Add(ProviderName(mpDeepSeek));
    ComboProvider.Items.Add(ProviderName(mpOff));
    ComboProvider.ItemIndex := Ord(FCfg.Provider);
    if ComboProvider.ItemIndex < 0 then ComboProvider.ItemIndex := 0;

    ComboMinScore.Items.Clear;
    ComboMinScore.Items.Add('0.00');
    ComboMinScore.Items.Add('0.10');
    ComboMinScore.Items.Add('0.15');
    ComboMinScore.Items.Add('0.20');
    ComboMinScore.Items.Add('0.30');
    ComboMinScore.Items.Add('0.40');
    s := FormatFloat('0.00', FCfg.Filter.MinScore);
    Sel := ComboMinScore.Items.IndexOf(s);
    if Sel < 0 then
    begin
      ComboMinScore.Items.Add(s);
      Sel := ComboMinScore.Items.Count - 1;
    end;
    ComboMinScore.ItemIndex := Sel;

    ComboFetchTopN.Items.Clear;
    ComboFetchTopN.Items.Add('0');
    ComboFetchTopN.Items.Add('2');
    ComboFetchTopN.Items.Add('4');
    ComboFetchTopN.Items.Add('6');
    ComboFetchTopN.Items.Add('8');
    Sel := ComboFetchTopN.Items.IndexOf(IntToStr(FCfg.FetchTopN));
    if Sel < 0 then
    begin
      ComboFetchTopN.Items.Add(IntToStr(FCfg.FetchTopN));
      Sel := ComboFetchTopN.Items.Count - 1;
    end;
    ComboFetchTopN.ItemIndex := Sel;

    EditInclude.Text := JoinWords(FCfg.Filter.IncludeWords, ' ');
    EditExclude.Text := JoinWords(FCfg.Filter.ExcludeWords, ' ');
    ChkAiFilter.Checked := FCfg.Filter.UseAiFilter;
    ChkFeedback.Checked := FCfg.Filter.UseFeedback;

    { 10pt for combo boxes per Z-Studio standard }
    ComboIntent.Font.Size := 10;
    ComboProvider.Font.Size := 10;
    ComboMinScore.Font.Size := 10;
    ComboFetchTopN.Font.Size := 10;
    GridResults.Font.Size := 10;

    GridResults.ColWidths[0] := 40;
    GridResults.ColWidths[1] := 500;
    GridResults.ColWidths[2] := 100;
    GridResults.ColWidths[3] := 80;
    GridResults.ColWidths[4] := 56;
    GridResults.ColWidths[5] := 156;
    GridResults.ColWidths[6] := Max(180, GridResults.Width - 940);
  finally
    FSyncingUi := False;
  end;
end;

procedure TSearchMainForm.LoadEnginesToUi;
var
  Cat: TEngineInfoArray;
  I: Integer;
begin
  Cat := EngineCatalog;
  FSyncingUi := True;
  try
    ChkListEngines.Items.Clear;
    for I := 0 to High(Cat) do
    begin
      ChkListEngines.Items.Add(SHORT_ENGINE_LABELS[I]);
      ChkListEngines.Checked[I] := EngineEnabled(FCfg, Cat[I].Name);
    end;
  finally
    FSyncingUi := False;
  end;
end;

procedure TSearchMainForm.SyncCfgFromUi;
var
  Cat: TEngineInfoArray;
  I, Idx: Integer;
begin
  Cat := EngineCatalog;
  Idx := ComboProvider.ItemIndex;
  if Idx < 0 then Idx := 0;
  case Idx of
    0: FCfg.Provider := mpLocal;
    1: FCfg.Provider := mpDeepSeek;
  else
    FCfg.Provider := mpOff;
  end;
  FCfg.Engines := nil;
  for I := 0 to High(Cat) do
    if ChkListEngines.Checked[I] then
    begin
      SetLength(FCfg.Engines, Length(FCfg.Engines) + 1);
      FCfg.Engines[High(FCfg.Engines)] := Cat[I].Name;
    end;
  FCfg.Filter.IncludeWords := SplitWords(EditInclude.Text);
  FCfg.Filter.ExcludeWords := SplitWords(EditExclude.Text);
  FCfg.Filter.MinScore := StrToFloatDef(Trim(ComboMinScore.Text), 0.15);
  FCfg.Filter.UseAiFilter := ChkAiFilter.Checked;
  FCfg.Filter.UseFeedback := ChkFeedback.Checked;
  FCfg.FetchTopN := EnsureRange(StrToIntDef(Trim(ComboFetchTopN.Text), 4), 0, 10);
end;

procedure TSearchMainForm.ApplyThemeNow;
begin
  SetZSTheme(FCfg.Theme <> 'dark');
  ApplyZSTheme(Self);
  if MemoAnswer <> nil then MemoAnswer.Color := GZSPalette.Surface;
  if MemoDetail <> nil then MemoDetail.Color := GZSPalette.Surface;
  if MemoLog <> nil then MemoLog.Color := GZSPalette.Surface;
  UpdateThemeUi;
  if GridResults <> nil then GridResults.Invalidate;
end;

procedure TSearchMainForm.UpdateThemeUi;
begin
  if FCfg.Theme = 'dark' then BtnTheme.Caption := '浅色主题'
  else BtnTheme.Caption := '深色主题';
  UpdateTabUi;
end;

procedure TSearchMainForm.UpdateTabUi;
var
  I: Integer;
  Lbl: TLabel;
begin
  if (TabBar = nil) or (MainPages = nil) then Exit;
  for I := 0 to TabBar.ControlCount - 1 do
    if TabBar.Controls[I] is TLabel then
    begin
      Lbl := TLabel(TabBar.Controls[I]);
      if ((Lbl = LblTabAnswer) and (MainPages.ActivePage = TabAnswer)) or
         ((Lbl = LblTabDetail) and (MainPages.ActivePage = TabDetail)) or
         ((Lbl = LblTabLog) and (MainPages.ActivePage = TabLog)) then
      begin
        Lbl.Font.Style := [fsBold];
        Lbl.Font.Color := GZSPalette.Accent;
        Lbl.Tag := 3;
      end
      else
      begin
        Lbl.Font.Style := [];
        Lbl.Font.Color := GZSPalette.Muted;
        Lbl.Tag := 1;
      end;
    end;
end;

procedure TSearchMainForm.MainPagesChange(Sender: TObject);
begin
  UpdateTabUi;
end;

procedure TSearchMainForm.TabLabelClick(Sender: TObject);
begin
  if Sender = LblTabAnswer then MainPages.ActivePage := TabAnswer
  else if Sender = LblTabDetail then MainPages.ActivePage := TabDetail
  else if Sender = LblTabLog then MainPages.ActivePage := TabLog;
  UpdateTabUi;
end;

function DrawTextU(ADC: HDC; const S: string; var R: TRect; Flags: UINT): Integer;
type
  TDrawTextWFn = function(hdc: HDC; lpchText: PWideChar; cchText: Integer;
    lprc: Pointer; format: UINT): Integer; stdcall;
var
  U: UnicodeString;
  Fn: TDrawTextWFn;
begin
  U := UTF8Decode(S);
  Fn := TDrawTextWFn(GetProcAddress(GetModuleHandleW('user32.dll'), 'DrawTextW'));
  if Assigned(Fn) then
    Result := Fn(ADC, PWideChar(U), Length(U), @R, Flags)
  else
    Result := DrawText(ADC, PChar(S), Length(S), R, Flags);
end;

procedure TSearchMainForm.CaptureClient(const FileName: string);
begin
  CaptureControlClient(Self, FileName);
end;

procedure TSearchMainForm.CaptureTo(const FileName: string);
begin
  if FCapturing then Exit;
  FCapturing := True;
  try
    UpdateTabUi;
    BringToFront;
    Application.ProcessMessages;
    Sleep(250);
    Application.ProcessMessages;
    CaptureClient(FileName);
  finally
    FCapturing := False;
  end;
end;

{ ------------------------------------------------------------------ lifecycle }

procedure TSearchMainForm.FormCreate(Sender: TObject);
begin
  BootLog('FormCreate enter');
  FCfg := LoadConfig;
  BootLog('FormCreate config loaded');
  FPipeline := nil;
  FShown := nil;
  FRawItems := nil;
  FHasResult := False;
  FShownOnce := False;
  FAutoQuery := '';
  FShotPath := '';
  FAutoTheme := '';
  FAutoTab := '';
  FAutoExitCode := 0;
  FSmokeChecks := TStringList.Create;
  FTimer := TTimer.Create(Self);
  FTimer.Interval := 250;
  FTimer.Enabled := False;
  FTimer.OnTimer := @PollTimer;
  ApplyThemeNow;
  BootLog('FormCreate theme ok');
  InitCombos;
  BootLog('FormCreate combos ok');
  LoadEnginesToUi;
  BootLog('FormCreate engines ok count=' + IntToStr(ChkListEngines.Items.Count));
  FillGrid(nil);
  BootLog('FormCreate grid ok');
  MemoAnswer.Text := '欢迎使用 ZSearch Studio —— 面向个人的 AI 深度搜索工具。' + #13#10 +
    '输入需求并回车：AI 先把需求改写成多条互补检索式，再并发查询你勾选的搜索引擎插件，' + #13#10 +
    '对前几条结果实际抓取正文并做 BM25 摘录，随后由反馈信息过滤器（必须/排除词、最低分、' + #13#10 +
    'AI 二次判定、有用/不相关反馈学习）二次过滤，最后输出带引用的答案或指定类型的结果。' + #13#10 +
    '计算源可在“设置”里切换：本地模型（LM Studio）、DeepSeek API，或不用模型（纯规则）。';
  MemoDetail.Text := '在结果表中选中一行查看完整详情：链接、磁力、得分依据、抓取状态与正文摘录。';
  MemoLog.Text := '日志将在这里实时滚动显示。';
  LblPhase.Caption := '就绪';
  ProgressSearch.Position := 0;
  LblFilterStatus.Caption := '过滤：等待搜索';
  StatusMain.Caption := '就绪：输入需求，选择结果类型与引擎后开始搜索';
  BootLog('FormCreate texts ok');
  ActiveControl := EditQuery;
  BootLog('FormCreate exit ok');
end;

procedure TSearchMainForm.StartAutoRun(const Query, ShotPath, Theme, TabName: string);
begin
  FAutoQuery := Query;
  FShotPath := ShotPath;
  FAutoTheme := LowerCase(Theme);
  FAutoTab := LowerCase(TabName);
  if FAutoTheme = 'dark' then FCfg.Theme := 'dark' else
  if FAutoTheme = 'light' then FCfg.Theme := 'light';
end;

procedure TSearchMainForm.SetTheme(const ATheme: string);
begin
  if ATheme = 'dark' then FCfg.Theme := 'dark' else FCfg.Theme := 'light';
  ApplyThemeNow;
end;

procedure TSearchMainForm.FormShow(Sender: TObject);
begin
  if FShownOnce then Exit;
  FShownOnce := True;
  ApplyThemeNow;
  ActiveControl := EditQuery;
  if FAutoQuery <> '' then
  begin
    EditQuery.Text := FAutoQuery;
    StartSearch(FAutoQuery);
  end;
end;

procedure TSearchMainForm.FormCloseQuery(Sender: TObject; var CanClose: Boolean);
var
  T0: QWord;
begin
  FTimer.Enabled := False;
  if FPipeline <> nil then
  begin
    FPipeline.RequestCancel;
    T0 := GetTickCount64;
    while (not FPipeline.Finished) and (GetTickCount64 - T0 < 3000) do
    begin
      Application.ProcessMessages;
      Sleep(20);
    end;
    FreeAndNil(FPipeline);
  end;
  CanClose := True;
end;

{ ------------------------------------------------------------------ search flow }

procedure TSearchMainForm.BtnSearchClick(Sender: TObject);
begin
  StartSearch(EditQuery.Text);
end;

procedure TSearchMainForm.BtnStopClick(Sender: TObject);
begin
  if FPipeline <> nil then
  begin
    FPipeline.RequestCancel;
    LblPhase.Caption := '正在停止…';
    StatusMain.Caption := '正在停止当前搜索…';
  end;
end;

procedure TSearchMainForm.StartSearch(const Query: string);
var
  Q: string;
begin
  Q := Trim(Query);
  if Q = '' then
  begin
    StatusMain.Caption := '请先输入搜索需求';
    EditQuery.SetFocus;
    Exit;
  end;
  if (FPipeline <> nil) then
  begin
    StatusMain.Caption := '已有搜索在运行，请先等待完成或点击“停止”';
    Exit;
  end;
  SyncCfgFromUi;
  try
    SaveConfig(FCfg);
  except
  end;
  FLastQuery := Q;
  FHasResult := False;
  FShown := nil;
  FRawItems := nil;
  FRawQuery := Q;
  FRawIntentIdx := EffectiveIntent(ComboIntent.ItemIndex, Q);
  FLastLogCount := 0;
  FillGrid(nil);
  MemoAnswer.Text := '正在搜索：' + Q + #13#10'进度与日志见“运行日志”页签。';
  MemoDetail.Text := '搜索完成后，在结果表中选中一行查看详情。';
  MemoLog.Text := '';
  MainPages.ActivePage := TabAnswer;
  ProgressSearch.Position := 0;
  LblPhase.Caption := '准备搜索…';
  LblFilterStatus.Caption := '过滤：搜索进行中…';
  StatusMain.Caption := '正在搜索：' + Q;
  BtnSearch.Enabled := False;
  BtnStop.Enabled := True;
  EditQuery.Enabled := False;
  BtnRefilter.Enabled := False;

  FPipeline := TSearchPipeline.Create(FCfg, Q, ComboIntent.ItemIndex, Trim(EditSite.Text));
  FPipeline.Start;
  FTimer.Enabled := True;
end;

procedure TSearchMainForm.PollTimer(Sender: TObject);
var
  St: TSearchStatus;
  I: Integer;
begin
  if FPipeline = nil then Exit;
  St := FPipeline.Snapshot;
  ProgressSearch.Position := St.Percent;
  LblPhase.Caption := St.Phase;
  if Length(St.Log) > FLastLogCount then
  begin
    for I := FLastLogCount to High(St.Log) do
      MemoLog.Lines.Add(St.Log[I]);
    FLastLogCount := Length(St.Log);
    MemoLog.SelStart := Length(MemoLog.Text);
    MemoLog.SelLength := 0;
  end;
  if St.Done then
  begin
    FTimer.Enabled := False;
    while not FPipeline.Finished do
    begin
      Application.ProcessMessages;
      Sleep(10);
    end;
    FreeAndNil(FPipeline);
    FinishSearch(St);
  end;
end;

procedure TSearchMainForm.FinishSearch(const St: TSearchStatus);
var
  Kept: Integer;
  KeptRule: Integer;
  Note: string;
begin
  FStatus := St;
  FHasResult := True;
  FShown := St.Items;
  FRawItems := St.RawItems;
  if Length(FRawItems) = 0 then FRawItems := Copy(St.Items);
  BtnSearch.Enabled := True;
  BtnStop.Enabled := False;
  EditQuery.Enabled := True;
  BtnRefilter.Enabled := True;
  ProgressSearch.Position := 100;
  LblPhase.Caption := '完成';
  FillGrid(FShown);

  if St.Answer <> '' then
    MemoAnswer.Text := St.Answer
  else if St.Error <> '' then
    MemoAnswer.Text := '本次搜索未完成：' + St.Error + #13#10'请检查网络、引擎开关或设置中的计算源配置。'
  else
    MemoAnswer.Text := '本次搜索没有可展示的答案。';

  MemoLog.Lines.Clear;
  MemoLog.Lines.AddStrings(St.Log);
  FLastLogCount := Length(St.Log);

  Kept := St.KeptCount;
  LblFilterStatus.Caption := Format('过滤：保留 %d / 召回 %d 条 · 类型：%s · %d 个检索式 · 用时 %.1f 秒',
    [Kept, St.TotalRaw, IntentLabels[EffectiveIntent(ComboIntent.ItemIndex, FLastQuery)],
     Length(St.Variants), St.ElapsedMs / 1000.0]);

  Note := '完成：' + IntToStr(Kept) + ' 条高相关结果（原始 ' + IntToStr(St.TotalRaw) + ' 条）· ' + St.Phase;
  if St.Error <> '' then
  begin
    Note := '未完成：' + St.Error;
    StatusMain.Caption := Note;
  end
  else
    StatusMain.Caption := Note;
  if St.AnswerErr <> '' then
    Note := Note + ' · AI 回答降级：' + St.AnswerErr;

  if Kept = 0 then
    MemoAnswer.Text := MemoAnswer.Text + #13#10#13#10 +
      '提示：没有结果通过反馈过滤器。可以在过滤条放宽最低分、清空排除词或点击“重新过滤”。'
  else
    MemoAnswer.Text := MemoAnswer.Text + #13#10#13#10 +
      '—— 来源：' + ProviderName(FCfg.Provider) + '；' + Note;

  MemoAnswer.SelStart := 0;
  MemoAnswer.SelLength := 0;
  if FShown <> nil then
    UpdateDetail(0)
  else
    UpdateDetail(-1);
  AutoCaptureIfNeeded;
  if Note = '' then ;
end;

procedure TSearchMainForm.AutoCaptureIfNeeded;
var
  TabName: string;
begin
  if FAutoQuery = '' then Exit;
  if FAutoTab = 'detail' then MainPages.ActivePage := TabDetail
  else if FAutoTab = 'log' then MainPages.ActivePage := TabLog
  else MainPages.ActivePage := TabAnswer;
  if FShotPath <> '' then
  begin
    try
      CaptureTo(FShotPath);
    except
      on E: Exception do FAutoExitCode := 3;
    end;
  end;
  if FStatus.Error <> '' then FAutoExitCode := 2;
  Close;
end;


function TSearchMainForm.SelectedItemIndex: Integer;
begin
  Result := -1;
  if GridResults.Row >= 1 then
    if GridResults.Row - 1 <= High(FShown) then
      Result := GridResults.Row - 1;
end;

function TSearchMainForm.SelectedItem(out It: TSearchItem): Boolean;
var
  Idx: Integer;
begin
  Idx := SelectedItemIndex;
  Result := (Idx >= 0) and (Idx < Length(FShown));
  if Result then It := FShown[Idx] else It := Default(TSearchItem);
end;

{ ------------------------------------------------------------------ grid & detail }

function StatusText(const It: TSearchItem): string;
begin
  if It.Matched then Result := '✓ 保留'
  else if Pos('AI 判定', It.BlockReason) = 1 then Result := 'AI 剔除'
  else if Pos('反馈过滤', It.BlockReason) = 1 then Result := '反馈剔除'
  else if Pos('命中排除词', It.BlockReason) = 1 then Result := '命中排除词'
  else if Pos('未包含必须词', It.BlockReason) = 1 then Result := '缺少必须词'
  else if Pos('得分', It.BlockReason) = 1 then Result := '低分过滤'
  else if It.BlockReason <> '' then Result := '已过滤'
  else Result := '未判定';
end;

procedure TSearchMainForm.FillGrid(const Items: TSearchItemArray);
var
  I: Integer;
  R: Integer;
begin
  GridResults.BeginUpdate;
  try
    GridResults.ColCount := 7;
    GridResults.FixedRows := 1;
    GridResults.RowCount := Max(2, Length(Items) + 1);
    GridResults.Cells[0, 0] := '#';
    GridResults.Cells[1, 0] := '标题';
    GridResults.Cells[2, 0] := '来源';
    GridResults.Cells[3, 0] := '类型';
    GridResults.Cells[4, 0] := '得分';
    GridResults.Cells[5, 0] := '状态';
    GridResults.Cells[6, 0] := '链接 / 域名';
    for I := 0 to High(Items) do
    begin
      R := I + 1;
      GridResults.Cells[0, R] := IntToStr(R);
      GridResults.Cells[1, R] := Items[I].Title;
      GridResults.Cells[2, R] := EngineLabel(Items[I].Engine);
      GridResults.Cells[3, R] := Items[I].Cat;
      if Items[I].Score > 0 then
        GridResults.Cells[4, R] := FormatFloat('0.00', Items[I].Score)
      else
        GridResults.Cells[4, R] := '-';
      GridResults.Cells[5, R] := StatusText(Items[I]);
      if Items[I].Kind = 'magnet' then
        GridResults.Cells[6, R] := 'magnet:' + Items[I].InfoHash
      else
        GridResults.Cells[6, R] := NormalizeUrl(Items[I].Url);
    end;
    GridResults.Row := 1;
  finally
    GridResults.EndUpdate;
  end;
end;

procedure TSearchMainForm.GridResultsDrawCell(Sender: TObject; ACol, ARow: Integer;
  Rect: TRect; State: TGridDrawState);
var
  Idx: Integer;
  It: TSearchItem;
  Bg, Fg: TColor;
  Txt: string;
  R: TRect;
begin
  if ARow = 0 then
  begin
    Bg := GZSPalette.SurfaceAlt;
    Fg := GZSPalette.Text;
    GridResults.Canvas.Font.Style := [fsBold];
  end
  else
  begin
    Idx := ARow - 1;
    if Idx < Length(FShown) then It := FShown[Idx] else It := Default(TSearchItem);
    if gdSelected in State then
    begin
      Bg := GZSPalette.SelectionBg;
      Fg := GZSPalette.Text;
    end
    else if It.Matched then
    begin
      Bg := GZSPalette.RowMatchBg;
      Fg := GZSPalette.Text;
    end
    else
    begin
      Bg := GZSPalette.RowBlockBg;
      Fg := GZSPalette.RowBlockText;
    end;
    GridResults.Canvas.Font.Style := [];
  end;
  GridResults.Canvas.Brush.Style := bsSolid;
  GridResults.Canvas.Brush.Color := Bg;
  GridResults.Canvas.FillRect(Rect);
  GridResults.Canvas.Pen.Color := GZSPalette.GridLine;
  GridResults.Canvas.MoveTo(Rect.Left, Rect.Bottom - 1);
  GridResults.Canvas.LineTo(Rect.Right, Rect.Bottom - 1);
  GridResults.Canvas.MoveTo(Rect.Right - 1, Rect.Top);
  GridResults.Canvas.LineTo(Rect.Right - 1, Rect.Bottom);
  GridResults.Canvas.Font.Color := Fg;
  Txt := GridResults.Cells[ACol, ARow];
  R := Rect;
  R.Left := R.Left + 6;
  R.Right := R.Right - 4;
  if ACol = 0 then
    DrawTextU(GridResults.Canvas.Handle, Txt, R,
      DT_CENTER or DT_VCENTER or DT_SINGLELINE or DT_NOPREFIX)
  else
    DrawTextU(GridResults.Canvas.Handle, Txt, R,
      DT_LEFT or DT_VCENTER or DT_SINGLELINE or DT_END_ELLIPSIS or DT_NOPREFIX);
end;

procedure TSearchMainForm.UpdateDetail(Idx: Integer);
var
  It: TSearchItem;
  L: TStringList;
  S: string;
  SelIdx: Integer;
begin
  if (Idx < 0) or (Idx > High(FShown)) then
  begin
    MemoDetail.Text := '暂无结果。';
    Exit;
  end;
  SelIdx := SelectedItemIndex;
  It := FShown[Idx];
  L := TStringList.Create;
  try
    L.Add('【标题】' + It.Title);
    L.Add('【链接】' + It.Url);
    L.Add('【来源】' + EngineLabel(It.Engine) + '（插件：' + It.Engine + '，类别：' + It.Kind + '）'); 
    L.Add('【判定】分类：' + It.Cat + ' · 得分：' + FormatFloat('0.00', It.Score) +
      ' · RRF：' + FormatFloat('0.0000', It.RrfScore) + ' · 状态：' + StatusText(It));
    if It.BlockReason <> '' then L.Add('【过滤原因】' + It.BlockReason);
    if It.CatReason <> '' then L.Add('【依据】' + It.CatReason);
    if It.Size <> '' then L.Add('【大小】' + It.Size);
    if It.InfoHash <> '' then L.Add('【InfoHash】' + It.InfoHash);
    if It.Magnet <> '' then L.Add('【Magnet】' + It.Magnet)
    else if It.Kind = 'magnet' then L.Add('【Magnet】未取到（仅保留详情页链接；可复制链接手动打开）');
    if It.PageTitle <> '' then L.Add('【页面标题】' + It.PageTitle);
    if It.CrawlNote <> '' then L.Add('【正文抓取】' + It.CrawlNote);
    L.Add('');
    L.Add('【搜索结果摘要】');
    if It.Snippet <> '' then L.Add(It.Snippet) else L.Add('（无摘要）');
    L.Add('');
    L.Add('【正文摘录（BM25 最相关段落）】');
    if It.Excerpt <> '' then L.Add(It.Excerpt) else L.Add('（该条未抓取正文或抓取失败；可查看“运行日志”了解原因）');
    MemoDetail.Text := L.Text;
    S := '已选第 ' + IntToStr(Idx + 1) + ' 条：' + It.Title;
    if SelIdx = Idx then ;
    StatusMain.Caption := S;
  finally
    L.Free;
  end;
end;

procedure TSearchMainForm.GridResultsClick(Sender: TObject);
begin
  UpdateDetail(SelectedItemIndex);
end;

procedure TSearchMainForm.GridResultsKeyUp(Sender: TObject; var Key: Word; Shift: TShiftState);
begin
  if (Key = VK_UP) or (Key = VK_DOWN) or (Key = VK_HOME) or (Key = VK_END) or (Key = VK_PRIOR) or (Key = VK_NEXT) then
    UpdateDetail(SelectedItemIndex);
end;

procedure TSearchMainForm.GridResultsDblClick(Sender: TObject);
begin
  BtnOpenUrlClick(nil);
end;

{ ------------------------------------------------------------------ filter & feedback }

procedure TSearchMainForm.DoRefilter;
var
  Items, Sorted_: TSearchItemArray;
  I, J, K, IntentIdx, Kept: Integer;
  Tmp: TSearchItem;
  SelUrl: string;
  SelRow: Integer;
begin
  if (not FHasResult) or (Length(FRawItems) = 0) then
  begin
    StatusMain.Caption := '还没有可重新过滤的结果，请先搜索';
    Exit;
  end;
  SyncCfgFromUi;
  if not FSmokeMode then
    try
      SaveConfig(FCfg);
    except
    end;
  SelUrl := '';
  if SelectedItemIndex >= 0 then SelUrl := FShown[SelectedItemIndex].Url;
  IntentIdx := EffectiveIntent(ComboIntent.ItemIndex, FRawQuery);
  Items := Copy(FRawItems);
  ApplyRules(FRawQuery, IntentIdx, FCfg, Items);
  Kept := CountMatched(Items);
  Sorted_ := nil;
  for I := 0 to High(Items) do
    if Items[I].Matched then
    begin
      SetLength(Sorted_, Length(Sorted_) + 1);
      Sorted_[High(Sorted_)] := Items[I];
    end;
  for I := 0 to High(Items) do
    if not Items[I].Matched then
    begin
      SetLength(Sorted_, Length(Sorted_) + 1);
      Sorted_[High(Sorted_)] := Items[I];
    end;
  Items := Sorted_;
  for I := 0 to High(Items) - 1 do
    for J := I + 1 to High(Items) do
      if (Items[I].Matched = Items[J].Matched) and (Items[J].Score > Items[I].Score) then
      begin
        Tmp := Items[I];
        Items[I] := Items[J];
        Items[J] := Tmp;
      end;
  FShown := Items;
  FillGrid(FShown);
  SelRow := 1;
  if SelUrl <> '' then
    for I := 0 to High(FShown) do
      if FShown[I].Url = SelUrl then
      begin
        SelRow := I + 1;
        Break;
      end;
  GridResults.Row := SelRow;
  UpdateDetail(SelectedItemIndex);
  LblFilterStatus.Caption := Format('重新过滤（规则 + 反馈）：保留 %d / 召回 %d 条 · 类型：%s',
    [Kept, Length(FRawItems), IntentLabels[IntentIdx]]);
  StatusMain.Caption := Format('重新过滤完成：保留 %d 条（召回 %d 条）', [Kept, Length(FRawItems)]);
  if (not FStatus.AnswerByAi) or (FStatus.AnswerErr <> '') then
  begin
    MemoAnswer.Text := BuildRuleAnswer(FRawQuery, IntentIdx, FShown, K) +
      #13#10#13#10'—— 已按当前过滤条件重新生成规则摘要';
    MemoAnswer.SelStart := 0;
    MemoAnswer.SelLength := 0;
  end;
  GridResults.Invalidate;
  if K = 0 then ;
end;

procedure TSearchMainForm.ComboIntentChange(Sender: TObject);
begin
  if FSyncingUi then Exit;
  if FHasResult and (FPipeline = nil) then DoRefilter;
end;

procedure TSearchMainForm.ComboProviderChange(Sender: TObject);
begin
  if FSyncingUi then Exit;
  SyncCfgFromUi;
  StatusMain.Caption := '计算源已切换为：' + ProviderName(FCfg.Provider) + '（下次搜索生效）';
end;

procedure TSearchMainForm.FilterControlChange(Sender: TObject);
begin
  if FSyncingUi then Exit;
  if FHasResult and (FPipeline = nil) then DoRefilter;
end;

procedure TSearchMainForm.BtnRefilterClick(Sender: TObject);
begin
  DoRefilter;
end;

procedure TSearchMainForm.BtnUpClick(Sender: TObject);
begin
  DoFeedback('up');
end;

procedure TSearchMainForm.BtnDownClick(Sender: TObject);
begin
  DoFeedback('down');
end;

procedure TSearchMainForm.DoFeedback(const Verdict: string);
var
  It: TSearchItem;
  E: TFeedbackEntry;
  Kept: Integer;
begin
  if not FHasResult then
  begin
    StatusMain.Caption := '还没有结果可反馈，请先搜索';
    Exit;
  end;
  if not SelectedItem(It) then
  begin
    StatusMain.Caption := '请先在结果表中选中一条结果';
    Exit;
  end;
  if It.Url = '' then Exit;
  E := Default(TFeedbackEntry);
  E.Url := It.Url;
  E.Title := It.Title;
  E.Domain := HostOf(It.Url);
  E.Verdict := Verdict;
  E.Query := FRawQuery;
  E.Time := FormatDateTime('yyyy-mm-dd hh:nn:ss', Now);
  try
    AppendFeedback(E);
  except
    on Ex: Exception do
    begin
      StatusMain.Caption := '写入反馈失败：' + Ex.Message;
      Exit;
    end;
  end;
  ChkFeedback.Checked := True;
  DoRefilter;
  Kept := CountMatched(FShown);
  if Verdict = 'up' then
    StatusMain.Caption := '已记录“有用”：该结果已加权保留，后续同类结果会优先（当前保留 ' + IntToStr(Kept) + ' 条）'
  else
    StatusMain.Caption := '已记录“不相关”：该结果已剔除，后续同查询会被反馈过滤器拦截（当前保留 ' + IntToStr(Kept) + ' 条）';
end;

{ ------------------------------------------------------------------ toolbar actions }

procedure TSearchMainForm.BtnThemeClick(Sender: TObject);
begin
  SyncCfgFromUi;
  if FCfg.Theme = 'dark' then FCfg.Theme := 'light' else FCfg.Theme := 'dark';
  ApplyThemeNow;
  try
    SaveConfig(FCfg);
  except
  end;
  StatusMain.Caption := '已切换为' + BoolToStr(FCfg.Theme <> 'dark', '浅色', '深色') + '主题（已记住选择）';
end;

procedure TSearchMainForm.BtnSettingsClick(Sender: TObject);
var
  Dlg: TSettingsForm;
begin
  Dlg := TSettingsForm.Create(Self);
  try
    Dlg.Cfg := FCfg;
    Dlg.LoadFromCfg;
    Dlg.LblTestResult.Caption := '尚未测试连接';
    Dlg.LblTestResult.Font.Color := GZSPalette.Muted;
    if Dlg.ShowModal = mrOk then
    begin
      FCfg := Dlg.Cfg;
      FSyncingUi := True;
      try
        ComboProvider.ItemIndex := Ord(FCfg.Provider);
      finally
        FSyncingUi := False;
      end;
      ApplyThemeNow;
      StatusMain.Caption := '设置已保存：' + ProviderName(FCfg.Provider) +
        Format('，抓取正文 %d 页，每引擎上限 %d 条，改写变体 %d 条', [FCfg.FetchTopN, FCfg.MaxPerEngine, FCfg.MaxVariants]);
      SyncCfgFromUi;
    end;
  finally
    Dlg.Free;
  end;
end;

procedure TSearchMainForm.BtnGuideClick(Sender: TObject);
const
  HELP_TEXT =
    'ZSearch Studio 使用步骤：' + #13#10 +
    '1. 在“搜索需求”里写清你要什么（信息、文档、文件、电影、视频或软件）；' + #13#10 +
    '2. “结果类型”选“自动识别”或手动指定；“指定站点”可填域名做站内深搜；' + #13#10 +
    '3. 勾选要用的搜索引擎插件（必应、360、夸克、百度、DuckDuckGo、GitHub、arXiv、HN、StackOverflow、LimeTorrents、磁力镜像）；' + #13#10 +
    '4. 回车开始：AI 改写检索式 → 多引擎召回 → 抓取正文 BM25 摘录 → 反馈过滤器二次过滤 → 带引用回答；' + #13#10 +
    '5. 在结果表里选中一行看“结果详情”，双击打开链接；用“有用 + / 不相关 −”教会过滤器；' + #13#10 +
    '6. 过滤条可改必须包含、排除词、最低分、抓取页数；点“重新过滤”立即重排，无需重新联网。' + #13#10 +
    '计算源在“设置”里切换：本地模型（LM Studio）、DeepSeek API 或纯规则模式。';
begin
  MessageDlg('使用说明', HELP_TEXT, mtInformation, [mbOK], 0);
end;

procedure TSearchMainForm.BtnAllEnginesClick(Sender: TObject);
var
  I: Integer;
begin
  FSyncingUi := True;
  try
    for I := 0 to ChkListEngines.Count - 1 do
      ChkListEngines.Checked[I] := True;
  finally
    FSyncingUi := False;
  end;
  StatusMain.Caption := '已勾选全部引擎插件';
end;

procedure TSearchMainForm.BtnNoEnginesClick(Sender: TObject);
var
  I: Integer;
begin
  FSyncingUi := True;
  try
    for I := 0 to ChkListEngines.Count - 1 do
      ChkListEngines.Checked[I] := False;
  finally
    FSyncingUi := False;
  end;
  StatusMain.Caption := '已清空引擎勾选（搜索前请至少勾选一个）';
end;

procedure TSearchMainForm.BtnOpenUrlClick(Sender: TObject);
var
  It: TSearchItem;
  Target: string;
  R: NativeUInt;
begin
  if not SelectedItem(It) then
  begin
    StatusMain.Caption := '请先选中一条结果';
    Exit;
  end;
  if (Copy(It.Url, 1, 4) = 'http') then Target := It.Url
  else if It.Magnet <> '' then Target := It.Magnet
  else Target := It.Url;
  if Target = '' then Exit;
  R := ShellExecuteW(Handle, 'open', PWideChar(WideString(Target)), nil, nil, SW_SHOWNORMAL);
  if R <= 32 then
    StatusMain.Caption := '系统无法打开该链接（可先“复制链接”后手动打开）'
  else
    StatusMain.Caption := '已调用系统默认程序打开：' + Copy(Target, 1, 80);
end;

procedure TSearchMainForm.BtnCopyUrlClick(Sender: TObject);
var
  It: TSearchItem;
begin
  if not SelectedItem(It) then
  begin
    StatusMain.Caption := '请先选中一条结果';
    Exit;
  end;
  Clipboard.AsText := It.Url;
  StatusMain.Caption := '已复制链接到剪贴板：' + Copy(It.Url, 1, 90);
end;

procedure TSearchMainForm.BtnCopyMagnetClick(Sender: TObject);
var
  It: TSearchItem;
begin
  if not SelectedItem(It) then
  begin
    StatusMain.Caption := '请先选中一条结果';
    Exit;
  end;
  if It.Magnet = '' then
  begin
    StatusMain.Caption := '这条结果没有 magnet 链接（可在“打开链接”进入详情页获取，或用磁力镜像插件重试）';
    Exit;
  end;
  Clipboard.AsText := It.Magnet;
  StatusMain.Caption := '已复制 magnet 链接到剪贴板（infohash ' + It.InfoHash + '）';
end;

function TSearchMainForm.BuildReport: string;
var
  L: TStringList;
  I, N: Integer;
  It: TSearchItem;
  Snip: string;
begin
  L := TStringList.Create;
  try
    L.Add('# ZSearch Studio 搜索报告');
    L.Add('');
    L.Add('- 生成时间：' + FormatDateTime('yyyy-mm-dd hh:nn:ss', Now));
    L.Add('- 搜索需求：' + FRawQuery);
    L.Add('- 结果类型：' + IntentLabels[EffectiveIntent(ComboIntent.ItemIndex, FRawQuery)]);
    L.Add('- 计算源：' + ProviderName(FCfg.Provider));
    L.Add('- 召回 ' + IntToStr(Length(FRawItems)) + ' 条，过滤保留 ' + IntToStr(CountMatched(FShown)) + ' 条');
    L.Add('- 引擎统计：');
    for I := 0 to High(FStatus.EngineStats) do
      L.Add('  - ' + FStatus.EngineStats[I]);
    L.Add('');
    L.Add('## AI 回答 / 摘要');
    L.Add('');
    L.Add(MemoAnswer.Text);
    L.Add('');
    L.Add('## 高相关结果');
    L.Add('');
    N := 0;
    for I := 0 to High(FShown) do
    begin
      It := FShown[I];
      if not It.Matched then Continue;
      Inc(N);
      L.Add(Format('%d. **%s** — %s（得分 %.2f）', [N, It.Title, EngineLabel(It.Engine), It.Score]));
      L.Add('   - 链接：' + It.Url);
      if It.Magnet <> '' then L.Add('   - 磁力：' + It.Magnet);
      if It.Size <> '' then L.Add('   - 大小：' + It.Size);
      if It.Excerpt <> '' then Snip := It.Excerpt else Snip := It.Snippet;
      Snip := WsCollapse(Snip);
      if UTF8Length(Snip) > 80 then Snip := UTF8Copy(Snip, 1, 80) + '…';
      if Snip <> '' then L.Add('   - 摘录：' + Snip);
      L.Add('');
    end;
    if N = 0 then L.Add('（无）');
    L.Add('');
    L.Add('## 被过滤的结果');
    L.Add('');
    N := 0;
    for I := 0 to High(FShown) do
    begin
      It := FShown[I];
      if It.Matched then Continue;
      Inc(N);
      L.Add('- ' + It.Title + ' — ' + It.Url);
      L.Add('  - 原因：' + It.BlockReason);
    end;
    if N = 0 then L.Add('（无）');
    Result := L.Text;
  finally
    L.Free;
  end;
end;

procedure TSearchMainForm.BtnExportClick(Sender: TObject);
var
  L: TStringList;
begin
  if not FHasResult then
  begin
    StatusMain.Caption := '还没有搜索结果可导出，请先搜索';
    Exit;
  end;
  ExportDialog.FileName := 'zsearch-report-' + FormatDateTime('yyyymmdd-hhnnss', Now) + '.md';
  if not ExportDialog.Execute then Exit;
  L := TStringList.Create;
  try
    try
      L.Text := BuildReport;
      L.SaveToFile(ExportDialog.FileName);
      StatusMain.Caption := '报告已导出：' + ExtractFileName(ExportDialog.FileName) +
        '（含答案、' + IntToStr(CountMatched(FShown)) + ' 条高相关结果与过滤说明）';
    except
      on E: Exception do
        StatusMain.Caption := '导出失败：' + E.Message;
    end;
  finally
    L.Free;
  end;
end;

{ ------------------------------------------------------------------ demo, smoke, capture }

function DemoItem(const Title, Url, Snippet, Engine, Kind, Cat: string; Score: Double;
  Matched: Boolean; const Reason, Magnet, IH, Size, Excerpt, Crawl: string): TSearchItem;
begin
  Result := Default(TSearchItem);
  Result.Title := Title;
  Result.Url := Url;
  Result.Snippet := Snippet;
  Result.Engine := Engine;
  Result.Kind := Kind;
  Result.Cat := Cat;
  Result.Score := Score;
  Result.RrfScore := Score / 10;
  Result.Matched := Matched;
  if Matched then Result.BlockReason := ''
  else Result.BlockReason := Reason;
  Result.CatReason := Reason;
  Result.Magnet := Magnet;
  Result.InfoHash := IH;
  Result.Size := Size;
  Result.Excerpt := Excerpt;
  Result.CrawlNote := Crawl;
end;

procedure TSearchMainForm.LoadDemoData;
var
  Items: TSearchItemArray;
  I: Integer;
begin
  SetLength(Items, 6);
  Items[0] := DemoItem('Z-AgentHub：开源多语言 MCP 智能体枢纽（AI 搜索子系统）',
    'https://github.com/PassByYou888/Z-AgentHub', '开源 AI Agent 枢纽，内置自研搜索插件与带引用的深度检索。',
    'github', 'api', '信息 / 资料', 0.91, True, '整句命中；词覆盖 4/4；开放API来源；', '', '', '',
    'Z-AgentHub 提供 MCP 网关、Relay 与 AI 搜索子系统，支持多引擎聚合与引用回答。',
    '正文 5120 字，8 段，BM25 摘录 18ms');
  Items[1] := DemoItem('AI 搜索工具怎么选？2026 年开源方案对比',
    'https://example.org/ai-search-2026', '对比多引擎召回、爬虫抓取与结果过滤能力，适合个人自建搜索器。',
    'bing', 'web', '信息 / 资料', 0.86, True, '整句命中；词覆盖 3/4；', '', '', '',
    '个人 AI 搜索器通常由查询改写、多路召回、正文抽取、过滤排序和带引用回答五段组成。',
    '正文 3860 字，6 段，BM25 摘录 22ms');
  Items[2] := DemoItem('ZSearch Studio 设计文档（PDF）',
    'https://example.org/docs/zsearch-studio.pdf', '讲解本地模型与 DeepSeek 双计算源、反馈信息过滤器与磁力插件设计。',
    'so360', 'web', '文档', 0.78, True, '词覆盖 3/4；意图词3命中；扩展名 .pdf；', '', '', '',
    '过滤器按必须包含词、排除词、最低分与反馈学习四层规则对召回结果二次排序。',
    '正文 2410 字，4 段，BM25 摘录 31ms');
  Items[3] := DemoItem('示例电影 4K BluRay 中英双字 磁力下载',
    'https://example.net/torrent/12345', '2160p HDR10 HEVC 中字，种子健康。',
    'limetorrents', 'magnet', '电影', 0.74, True, '磁力来源；意图词4命中；已取到 magnet；',
    'magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567&dn=Demo.Movie.2026.2160p',
    '0123456789abcdef0123456789abcdef01234567', '18.6 GB',
    '2160p HDR10 HEVC DTS-HD 中英双字，文件列表含正片与花絮。', '正文 620 字');
  Items[4] := DemoItem('广告推广：领取优惠券限时优惠',
    'https://ads.example.com/promo', '点击领取红包，全网最低价。',
    'baidu', 'web', '信息 / 资料', 0.05, False, '命中排除词：广告', '', '', '', '', '');
  Items[5] := DemoItem('某网盘资源打包下载（已失效）',
    'https://example.org/pan/old-link', '网盘链接已过期。',
    'quark', 'web', '信息 / 资料', 0.02, False, '得分 0.02 低于阈值 0.15', '', '', '', '', '');
  FShown := Items;
  FRawItems := Copy(Items);
  FRawQuery := '开源 AI 搜索工具 文档 与 电影磁力';
  FLastQuery := FRawQuery;
  FHasResult := True;
  FStatus := Default(TSearchStatus);
  FStatus.Done := True;
  FStatus.TotalRaw := 6;
  FStatus.KeptCount := 4;
  FStatus.ElapsedMs := 3200;
  SetLength(FStatus.EngineStats, 4);
  FStatus.EngineStats[0] := '必应：8 条 · 820ms';
  FStatus.EngineStats[1] := '360搜索：8 条 · 640ms';
  FStatus.EngineStats[2] := 'GitHub：8 条 · 410ms';
  FStatus.EngineStats[3] := 'LimeTorrents：6 条 · 1580ms';
  FStatus.AnswerByAi := True;
  FStatus.Answer := '（演示数据）根据以上资料：个人 AI 搜索器一般由查询改写、多引擎召回、正文抓取、反馈过滤与带引用回答五段组成 [1][2]。' + #13#10 +
    '- 支持本地模型与 DeepSeek 双计算源，可按需切换或退化为纯规则模式 [1][3]。' + #13#10 +
    '- 反馈信息过滤器包含必须词、排除词、最低分、AI 二次判定与反馈学习 [2][3]。' + #13#10 +
    '- 磁力类需求可在检索结果中直接提取 magnet 链接 [4]。';
  FillGrid(FShown);
  MemoAnswer.Text := FStatus.Answer;
  MemoLog.Text := '开始搜索：' + FRawQuery + #13#10 +
    '期望类型：信息 / 资料；计算源：本地模型（LM Studio）' + #13#10 +
    'AI 改写得到 2 条互补检索式：' + #13#10 + '  · open source ai search tool' + #13#10 +
    '  [必应] 必应：8 条 · 820ms' + #13#10 + '  [360搜索] 360搜索：8 条 · 640ms' + #13#10 +
    '  [GitHub] GitHub：8 条 · 410ms' + #13#10 + '  [LimeTorrents] LimeTorrents：6 条 · 1580ms' + #13#10 +
    '原始召回 6 条（演示数据）' + #13#10 + '规则过滤：保留 4 / 6' + #13#10 +
    'AI 二次判定完成：共复核 4 条，保留 4 条' + #13#10 + '完成：耗时 3.2 秒，原始 6 条，保留 4 条';
  LblFilterStatus.Caption := '过滤：保留 4 / 召回 6 条 · 类型：信息 / 资料 · 3 个检索式 · 用时 3.2 秒';
  LblPhase.Caption := '完成';
  ProgressSearch.Position := 100;
  StatusMain.Caption := '演示数据已加载：4 条保留 / 6 条召回';
  UpdateDetail(0);
  GridResults.Row := 1;
  GridResults.Invalidate;
  if I = 0 then ;
end;

function TSearchMainForm.RunSmokeChecks(out Checks: TStringArray; out AllOk: Boolean): Boolean;
var
  I, Before, After: Integer;
  Dlg: TSettingsForm;
  Ok: Boolean;
  ThemeBefore: string;
begin
  if FSmokeChecks = nil then FSmokeChecks := TStringList.Create;
  FSmokeChecks.Clear;
  FSmokeMode := True;
  LoadDemoData;

  CheckMark((EditQuery <> nil) and (GridResults <> nil) and (ChkListEngines <> nil) and
    (MainPages <> nil) and (MemoAnswer <> nil) and (MemoDetail <> nil) and (MemoLog <> nil),
    'main controls exist');
  CheckMark(ChkListEngines.Count = 11, 'engine checklist has 11 plugins');
  CheckMark(ComboIntent.Items.Count = INTENT_COUNT, 'intent combo has 8 items');
  CheckMark(ComboProvider.Items.Count = 3, 'provider combo has 3 items');
  CheckMark(GridResults.RowCount = 7, 'demo grid rows = 7');
  CheckMark(CountMatched(FShown) = 4, 'demo matched = 4');
  CheckMark(Pos('来源', MemoDetail.Text) > 0, 'detail memo filled');
  CheckMark(Pos('演示数据', MemoAnswer.Text) > 0, 'answer memo filled');
  CheckMark(Pos('完成：', MemoLog.Text) > 0, 'log memo filled');

  { theme toggle round-trip }
  ThemeBefore := FCfg.Theme;
  FCfg.Theme := 'dark';
  ApplyThemeNow;
  CheckMark((not GZSPalette.Light) and (BtnTheme.Caption = '浅色主题'), 'dark theme applied');
  FCfg.Theme := ThemeBefore;
  ApplyThemeNow;
  CheckMark(GZSPalette.Light, 'light theme restored');

  { rule refilter: baseline with current default rules, then include word narrows result }
  DoRefilter;
  Before := CountMatched(FShown);
  BootLog(Format('smoke refilter baseline=%d (demo hardcoded=4)', [Before]));
  FSyncingUi := True;
  try
    EditInclude.Text := 'Z-AgentHub';
    ComboMinScore.ItemIndex := ComboMinScore.Items.IndexOf('0.00');
    ChkFeedback.Checked := False;
  finally
    FSyncingUi := False;
  end;
  DoRefilter;
  After := CountMatched(FShown);
  BootLog(Format('smoke refilter include=%d', [After]));
  CheckMark((After >= 1) and (After <= Before), 'include-word refilter narrows result');
  FSyncingUi := True;
  try
    EditInclude.Text := '';
    ComboMinScore.ItemIndex := ComboMinScore.Items.IndexOf('0.15');
    ChkFeedback.Checked := True;
  finally
    FSyncingUi := False;
  end;
  DoRefilter;
  CheckMark(CountMatched(FShown) = Before, 'refilter restores matched count');

  { tabs }
  MainPages.ActivePage := TabDetail;
  CheckMark(MainPages.ActivePage = TabDetail, 'detail tab active');
  MainPages.ActivePage := TabLog;
  CheckMark(MainPages.ActivePage = TabLog, 'log tab active');
  MainPages.ActivePage := TabAnswer;
  CheckMark(MainPages.ActivePage = TabAnswer, 'answer tab active');

  { report builder }
  CheckMark((Pos('# ZSearch Studio 搜索报告', BuildReport) > 0) and (Pos('高相关结果', BuildReport) > 0),
    'markdown report builds');

  { settings dialog create / close }
  Dlg := TSettingsForm.Create(Self);
  try
    Dlg.Cfg := FCfg;
    Dlg.LoadFromCfg;
    Dlg.Show;
    Application.ProcessMessages;
    CheckMark((Dlg.ComboProvider.Items.Count = 3) and (Dlg.EditLocalUrl.Text <> ''), 'settings dialog builds');
    Dlg.Close;
  finally
    Dlg.Free;
  end;

  Ok := True;
  for I := 0 to FSmokeChecks.Count - 1 do
    if Copy(FSmokeChecks[I], 1, 4) <> 'PASS' then Ok := False;
  AllOk := Ok;
  SetLength(Checks, FSmokeChecks.Count);
  for I := 0 to FSmokeChecks.Count - 1 do Checks[I] := FSmokeChecks[I];
  GridResults.Invalidate;
  FSmokeMode := False;
  Result := Ok;
end;

end.