unit ZSearch.SettingsForm;

{ Settings dialog: model provider (local / DeepSeek / rules only), runtime limits,
  optional engine credentials. Loads from and saves to zsearch.config.json. }

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Math, Forms, Controls, Graphics, StdCtrls, ExtCtrls,
  ZSearch.Types, ZSearch.Llm, ZSearch.Theme;

type
  TSettingsForm = class(TForm)
    HeaderPanel: TPanel;
    LblSettingsTitle: TLabel;
    LblSettingsSub: TLabel;
    PnlProvider: TPanel;
    LblGrpProvider: TLabel;
    LblProvider: TLabel;
    ComboProvider: TComboBox;
    LblLocalUrl: TLabel;
    EditLocalUrl: TEdit;
    LblLocalHint: TLabel;
    LblLocalModel: TLabel;
    EditLocalModel: TEdit;
    LblDsKey: TLabel;
    EditDsKey: TEdit;
    LblDsModel: TLabel;
    EditDsModel: TEdit;
    LblDsBase: TLabel;
    EditDsBase: TEdit;
    LblDsHint: TLabel;
    PnlRuntime: TPanel;
    LblGrpRuntime: TLabel;
    LblTimeout: TLabel;
    EditTimeout: TEdit;
    LblFetchTimeout: TLabel;
    EditFetchTimeout: TEdit;
    LblPerEngine: TLabel;
    EditMaxPerEngine: TEdit;
    LblFetchTopN: TLabel;
    EditFetchTopN: TEdit;
    LblMaxVariants: TLabel;
    EditMaxVariants: TEdit;
    LblRuntimeHint: TLabel;
    PnlCred: TPanel;
    LblGrpCred: TLabel;
    LblBaidu: TLabel;
    EditBaiduCookie: TEdit;
    LblGithub: TLabel;
    EditGithubToken: TEdit;
    FooterPanel: TPanel;
    LblTestResult: TLabel;
    BtnTestProvider: TButton;
    BtnSave: TButton;
    BtnCancel: TButton;
    procedure FormCreate(Sender: TObject);
    procedure ComboProviderChange(Sender: TObject);
    procedure BtnTestProviderClick(Sender: TObject);
    procedure BtnSaveClick(Sender: TObject);
    procedure BtnCancelClick(Sender: TObject);
  private
    FCfg: TSearchConfig;
    procedure LoadToUi;
    procedure UiToCfg(var C: TSearchConfig);
    function IntEdit(E: TEdit; Def, Lo, Hi: Integer): Integer;
    procedure UpdateProviderState;
  public
    property Cfg: TSearchConfig read FCfg write FCfg;
    procedure LoadFromCfg;
  end;

var
  SettingsForm: TSettingsForm;

implementation

{$R *.lfm}

procedure TSettingsForm.LoadFromCfg;
begin
  LoadToUi;
end;

function TSettingsForm.IntEdit(E: TEdit; Def, Lo, Hi: Integer): Integer;
var
  V: Integer;
begin
  if not TryStrToInt(Trim(E.Text), V) then V := Def;
  Result := EnsureRange(V, Lo, Hi);
end;

procedure TSettingsForm.UpdateProviderState;
begin
  { Editing is always allowed; fields are simply ignored by the active provider. }
end;

procedure TSettingsForm.LoadToUi;
begin
  ComboProvider.ItemIndex := Ord(FCfg.Provider);
  EditLocalUrl.Text := FCfg.LocalBaseUrl;
  EditLocalModel.Text := FCfg.LocalModel;
  EditDsKey.Text := FCfg.DeepSeekApiKey;
  EditDsModel.Text := FCfg.DeepSeekModel;
  EditDsBase.Text := FCfg.DeepSeekBaseUrl;
  EditTimeout.Text := IntToStr(FCfg.TimeoutSec);
  EditFetchTimeout.Text := IntToStr(FCfg.FetchTimeoutSec);
  EditMaxPerEngine.Text := IntToStr(FCfg.MaxPerEngine);
  EditFetchTopN.Text := IntToStr(FCfg.FetchTopN);
  EditMaxVariants.Text := IntToStr(FCfg.MaxVariants);
  EditBaiduCookie.Text := FCfg.BaiduCookie;
  EditGithubToken.Text := FCfg.GithubToken;
end;

procedure TSettingsForm.UiToCfg(var C: TSearchConfig);
var
  Idx: Integer;
begin
  Idx := ComboProvider.ItemIndex;
  if Idx < 0 then Idx := 0;
  case Idx of
    0: C.Provider := mpLocal;
    1: C.Provider := mpDeepSeek;
  else
    C.Provider := mpOff;
  end;
  C.LocalBaseUrl := Trim(EditLocalUrl.Text);
  C.LocalModel := Trim(EditLocalModel.Text);
  C.DeepSeekApiKey := Trim(EditDsKey.Text);
  C.DeepSeekModel := Trim(EditDsModel.Text);
  C.DeepSeekBaseUrl := Trim(EditDsBase.Text);
  C.TimeoutSec := IntEdit(EditTimeout, 20, 3, 120);
  C.FetchTimeoutSec := IntEdit(EditFetchTimeout, 15, 3, 120);
  C.MaxPerEngine := IntEdit(EditMaxPerEngine, 8, 1, 30);
  C.FetchTopN := IntEdit(EditFetchTopN, 4, 0, 10);
  C.MaxVariants := IntEdit(EditMaxVariants, 3, 1, 5);
  C.BaiduCookie := Trim(EditBaiduCookie.Text);
  C.GithubToken := Trim(EditGithubToken.Text);
end;

procedure TSettingsForm.FormCreate(Sender: TObject);
begin
  ComboProvider.Items.Clear;
  ComboProvider.Items.Add(ProviderName(mpLocal));
  ComboProvider.Items.Add(ProviderName(mpDeepSeek));
  ComboProvider.Items.Add(ProviderName(mpOff));
  LoadToUi;
  ApplyZSTheme(Self);
  if LblTestResult <> nil then
    LblTestResult.Font.Color := GZSPalette.Muted;
end;

procedure TSettingsForm.ComboProviderChange(Sender: TObject);
begin
  UpdateProviderState;
end;

procedure TSettingsForm.BtnTestProviderClick(Sender: TObject);
var
  Tmp: TSearchConfig;
  Detail: string;
  Ok: Boolean;
begin
  UiToCfg(Tmp);
  LblTestResult.Caption := '正在测试连接…';
  LblTestResult.Font.Color := GZSPalette.Muted;
  Screen.Cursor := crHourGlass;
  Application.ProcessMessages;
  try
    Ok := TestProvider(Tmp, Detail);
  finally
    Screen.Cursor := crDefault;
  end;
  LblTestResult.Caption := Detail;
  if Ok then LblTestResult.Font.Color := GZSPalette.Success
  else LblTestResult.Font.Color := GZSPalette.Warning;
end;

procedure TSettingsForm.BtnSaveClick(Sender: TObject);
var
  C: TSearchConfig;
begin
  C := FCfg;
  UiToCfg(C);
  FCfg := C;
  try
    SaveConfig(FCfg);
  except
    on E: Exception do
    begin
      LblTestResult.Caption := '保存失败：' + E.Message;
      LblTestResult.Font.Color := GZSPalette.Danger;
      Exit;
    end;
  end;
  ModalResult := mrOk;
end;

procedure TSettingsForm.BtnCancelClick(Sender: TObject);
begin
  ModalResult := mrCancel;
end;

end.