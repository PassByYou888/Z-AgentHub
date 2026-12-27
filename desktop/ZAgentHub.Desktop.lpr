program ZAgentHubDesktop;

{$mode objfpc}{$H+}

{$R 'zagenthub.res'}

uses
  {$IFDEF UNIX}
  cthreads,
  {$ENDIF}
  Interfaces, Forms, ZAgentHub.Desktop.Main;
{$R *.res}

begin
  RequireDerivedFormResource := True;
  Application.Scaled := True;
  Application.Initialize;
  Application.Title := 'Z-AgentHub 桌面控制台';
  Application.CreateForm(TMainForm, MainForm);
  MainForm.OnShow := @MainForm.FormShow;
  MainForm.OnClose := @MainForm.FormClose;
  Application.Run;
end.