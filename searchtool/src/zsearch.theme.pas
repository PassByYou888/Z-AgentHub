unit ZSearch.Theme;

{ Light / dark palette for ZSearch Studio forms.
  All visible controls live in .lfm files; this unit only applies colors. }

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Windows, Graphics, Controls, Forms, StdCtrls, Grids, ComCtrls, ExtCtrls, CheckLst,
  ZSearch.Types;

type
  TZSPalette = record
    Light: Boolean;
    Bg, Surface, SurfaceAlt, Header, Border: TColor;
    Text, Muted, Accent, AccentSoft: TColor;
    Success, Warning, Danger: TColor;
    RowMatchBg, RowMatchText, RowBlockBg, RowBlockText, SelectionBg: TColor;
    InputBg, GridLine, StatusBg, StatusText: TColor;
  end;

var
  GZSPalette: TZSPalette;

procedure SetZSTheme(ALight: Boolean);
function ZSThemeIsLight: Boolean;
procedure ApplyZSTheme(AForm: TCustomForm);
procedure SetLabelTone(ALabel: TLabel; AColor: TColor);
function CaptureControlClient(C: TWinControl; const FileName: string): Boolean;

implementation

function PrintWindowDynT(AHandle: HWND; ADC: HDC): Boolean;
type
  TPrintWindowFn = function(hwnd: HWND; hdcBlt: HDC; nFlags: UINT): BOOL; stdcall;
var
  Fn: TPrintWindowFn;
begin
  Fn := TPrintWindowFn(GetProcAddress(GetModuleHandleW('user32.dll'), 'PrintWindow'));
  if Assigned(Fn) then
    Result := Fn(AHandle, ADC, 2)
  else
    Result := False;
end;

function BitmapLooksBlankT(ABitmap: TBitmap): Boolean;
var
  J, X, W, H: Integer;
  Line: PByte;
begin
  Result := True;
  W := ABitmap.Width;
  H := ABitmap.Height;
  for J := 0 to H - 1 do
  begin
    Line := ABitmap.ScanLine[J];
    for X := 0 to W * 3 - 1 do
    begin
      if (Line^ <> 0) and (Line^ <> 255) then
        Exit(False);
      Inc(Line);
    end;
  end;
end;

function CaptureControlClient(C: TWinControl; const FileName: string): Boolean;
const
  WM_PRINT_ = $0317;
  PRF_ALL = $3C; { CLIENT | ERASEBKGND | CHILDREN | OWNED (no NONCLIENT) }
var
  WR: TRect;
  P: TPoint;
  WW, WH, CW, CH, OffX, OffY, Y: Integer;
  Full, Bmp: TBitmap;
begin
  Result := False;
  if (C = nil) or (C.Handle = 0) then Exit;
  GetWindowRect(C.Handle, WR);
  WW := WR.Right - WR.Left;
  WH := WR.Bottom - WR.Top;
  CW := C.ClientWidth;
  CH := C.ClientHeight;
  if (WW <= 0) or (WH <= 0) or (CW <= 0) or (CH <= 0) then Exit;
  P.X := 0;
  P.Y := 0;
  P := C.ClientToScreen(P);
  OffX := P.X - WR.Left;
  OffY := P.Y - WR.Top;
  Full := TBitmap.Create;
  try
    Full.PixelFormat := pf24bit;
    Full.SetSize(WW, WH);
    Full.Canvas.Brush.Color := clWhite;
    Full.Canvas.FillRect(Bounds(0, 0, WW, WH));
    Windows.SendMessage(C.Handle, WM_PRINT_, PtrUInt(Full.Canvas.Handle), PtrInt(PRF_ALL));
    if BitmapLooksBlankT(Full) then
      PrintWindowDynT(C.Handle, Full.Canvas.Handle);
    Bmp := TBitmap.Create;
    try
      Bmp.PixelFormat := pf24bit;
      Bmp.SetSize(CW, CH);
      for Y := 0 to CH - 1 do
        Move(Full.ScanLine[OffY + Y]^, Bmp.ScanLine[Y]^, CW * 3);
      Bmp.SaveToFile(FileName);
      Result := True;
    finally
      Bmp.Free;
    end;
  finally
    Full.Free;
  end;
end;

procedure SetZSTheme(ALight: Boolean);
begin
  GZSPalette.Light := ALight;
  if ALight then
  begin
    GZSPalette.Bg := RGB(244, 247, 251);
    GZSPalette.Surface := RGB(255, 255, 255);
    GZSPalette.SurfaceAlt := RGB(239, 243, 249);
    GZSPalette.Header := RGB(255, 255, 255);
    GZSPalette.Border := RGB(208, 215, 226);
    GZSPalette.Text := RGB(31, 41, 55);
    GZSPalette.Muted := RGB(86, 101, 122);
    GZSPalette.Accent := RGB(15, 108, 189);
    GZSPalette.AccentSoft := RGB(230, 242, 251);
    GZSPalette.Success := RGB(21, 128, 61);
    GZSPalette.Warning := RGB(180, 83, 9);
    GZSPalette.Danger := RGB(185, 28, 28);
    GZSPalette.RowMatchBg := RGB(234, 246, 255);
    GZSPalette.RowMatchText := RGB(11, 79, 108);
    GZSPalette.RowBlockBg := RGB(241, 245, 249);
    GZSPalette.RowBlockText := RGB(100, 116, 139);
    GZSPalette.SelectionBg := RGB(214, 234, 248);
    GZSPalette.InputBg := RGB(255, 255, 255);
    GZSPalette.GridLine := RGB(226, 232, 240);
    GZSPalette.StatusBg := RGB(255, 255, 255);
    GZSPalette.StatusText := RGB(51, 65, 85);
  end
  else
  begin
    GZSPalette.Bg := RGB(17, 24, 39);
    GZSPalette.Surface := RGB(31, 41, 55);
    GZSPalette.SurfaceAlt := RGB(24, 33, 47);
    GZSPalette.Header := RGB(24, 33, 47);
    GZSPalette.Border := RGB(55, 65, 81);
    GZSPalette.Text := RGB(243, 244, 246);
    GZSPalette.Muted := RGB(156, 163, 175);
    GZSPalette.Accent := RGB(56, 189, 248);
    GZSPalette.AccentSoft := RGB(12, 74, 110);
    GZSPalette.Success := RGB(74, 222, 128);
    GZSPalette.Warning := RGB(251, 191, 36);
    GZSPalette.Danger := RGB(248, 113, 113);
    GZSPalette.RowMatchBg := RGB(18, 52, 71);
    GZSPalette.RowMatchText := RGB(224, 242, 254);
    GZSPalette.RowBlockBg := RGB(21, 30, 43);
    GZSPalette.RowBlockText := RGB(124, 139, 161);
    GZSPalette.SelectionBg := RGB(30, 58, 95);
    GZSPalette.InputBg := RGB(17, 24, 39);
    GZSPalette.GridLine := RGB(43, 54, 72);
    GZSPalette.StatusBg := RGB(15, 22, 34);
    GZSPalette.StatusText := RGB(203, 213, 225);
  end;
end;

function ZSThemeIsLight: Boolean;
begin
  Result := GZSPalette.Light;
end;

procedure SetLabelTone(ALabel: TLabel; AColor: TColor);
begin
  if ALabel <> nil then ALabel.Font.Color := AColor;
end;

procedure ApplyToControl(C: TControl);
var
  I: Integer;
begin
  if C is TLabel then
  begin
    TLabel(C).Font.Color := GZSPalette.Text;
    if C.Tag = 1 then TLabel(C).Font.Color := GZSPalette.Muted;
    if C.Tag = 2 then TLabel(C).Font.Color := GZSPalette.Danger;
    if C.Tag = 3 then TLabel(C).Font.Color := GZSPalette.Accent;
  end
  else if C is TPanel then
  begin
    TPanel(C).Color := GZSPalette.Surface;
    if C.Tag = 1 then TPanel(C).Color := GZSPalette.SurfaceAlt;
    if C.Tag = 2 then TPanel(C).Color := GZSPalette.Header;
    if C.Tag = 3 then TPanel(C).Color := GZSPalette.Bg;
    TPanel(C).ParentBackground := False;
    TPanel(C).Font.Color := GZSPalette.Text;
  end
  else if C is TButton then
  begin
    TButton(C).Color := GZSPalette.SurfaceAlt;
    TButton(C).Font.Color := GZSPalette.Text;
    TButton(C).Font.Name := 'Microsoft YaHei UI';
  end
  else if C is TCheckBox then
  begin
    TCheckBox(C).Font.Color := GZSPalette.Text;
    TCheckBox(C).Color := TControl(C).Parent.Color;
  end
  else if C is TEdit then
  begin
    TEdit(C).Color := GZSPalette.InputBg;
    TEdit(C).Font.Color := GZSPalette.Text;
  end
  else if C is TComboBox then
  begin
    TComboBox(C).Color := GZSPalette.InputBg;
    TComboBox(C).Font.Color := GZSPalette.Text;
  end
  else if C is TCheckListBox then
  begin
    TCheckListBox(C).Color := GZSPalette.InputBg;
    TCheckListBox(C).Font.Color := GZSPalette.Text;
  end
  else if C is TStringGrid then
  begin
    TStringGrid(C).Color := GZSPalette.Surface;
    TStringGrid(C).FixedColor := GZSPalette.SurfaceAlt;
    TStringGrid(C).Font.Color := GZSPalette.Text;
  end
  else if C is TMemo then
  begin
    TMemo(C).Color := GZSPalette.Surface;
    if C.Tag = 1 then TMemo(C).Color := GZSPalette.SurfaceAlt;
    TMemo(C).Font.Color := GZSPalette.Text;
  end
  else if C is TPageControl then
  begin
    TPageControl(C).Color := GZSPalette.SurfaceAlt;
    TPageControl(C).Font.Color := GZSPalette.Text;
  end
  else if C is TTabSheet then
  begin
    TTabSheet(C).Color := GZSPalette.Surface;
  end
  else if C is TStatusBar then
  begin
    TStatusBar(C).Color := GZSPalette.StatusBg;
    TStatusBar(C).Font.Color := GZSPalette.StatusText;
  end;
  if C is TWinControl then
    for I := 0 to TWinControl(C).ControlCount - 1 do
      ApplyToControl(TWinControl(C).Controls[I]);
end;

procedure ApplyZSTheme(AForm: TCustomForm);
var
  I: Integer;
begin
  if AForm = nil then Exit;
  AForm.Color := GZSPalette.Bg;
  AForm.Font.Color := GZSPalette.Text;
  for I := 0 to AForm.ControlCount - 1 do
    ApplyToControl(AForm.Controls[I]);
  AForm.Invalidate;
end;

initialization
  SetZSTheme(True);
end.