unit ZAgentHub.Desktop.Core;

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, Process, pipes, fphttpclient, fpjson, jsonparser;

type
  TChatTaskInfo = record
    TaskId: string;
    Status: string;
    Answer: string;
    ErrorText: string;
  end;

function FindRepoRoot(const StartDir: string): string;
function FindPythonExe: string;
function JoinPath(const A, B: string): string;
function EnsureLocalConfig(const RepoRoot, ConfigPath: string; out ErrMsg: string): Boolean;
procedure LoadConfigValues(const ConfigPath: string; out Host: string; out Port: Integer;
  out Token: string; out UsedDefaultToken: Boolean);
function ResolveLocalToken(const RawToken: string): string;
function JsonQuote(const S: string): string;
function HttpRequest(const Method, URL, Token, Body: string; out RespBody: string;
  out StatusCode: Integer; out ErrMsg: string): Boolean;
function JsonGetString(const JsonText, Path: string): string;
function JsonGetBool(const JsonText, Path: string; Default: Boolean): Boolean;
function CheckPythonConfig(const RepoRoot, PythonExe, ConfigPath: string; out Detail: string): Boolean;
function CreateSession(const BaseURL, Token, Agent: string; out SessionId, ErrMsg: string): Boolean;
function SendSessionMessage(const BaseURL, Token, SessionId, Agent, Message: string;
  out TaskId, ErrMsg: string): Boolean;
function FetchTask(const BaseURL, Token, TaskId: string; out Info: TChatTaskInfo;
  out ErrMsg: string): Boolean;
function IsTerminalStatus(const Status: string): Boolean;
function ReadStreamAvailable(AStream: TStream; out Chunk: string): Boolean;

implementation

const
  DEFAULT_HOST = '127.0.0.1';
  DEFAULT_PORT = 19200;
  LOCAL_ADMIN_TOKEN = 'zah-local-admin-token';
  LOCAL_OPERATOR_TOKEN = 'zah-local-operator-token';
  LOCAL_VIEWER_TOKEN = 'zah-local-viewer-token';
  MAX_CAPTURE = 262144;

function JoinPath(const A, B: string): string;
begin
  if (A <> '') and (A[Length(A)] in ['\', '/']) then
    Result := A + B
  else
    Result := A + DirectorySeparator + B;
end;

function FindRepoRoot(const StartDir: string): string;
  function SearchUp(const AStart: string): string;
  var
    Dir, Parent: string;
    I: Integer;
  begin
    Result := '';
    Dir := ExcludeTrailingPathDelimiter(AStart);
    for I := 0 to 10 do
    begin
      if FileExists(JoinPath(JoinPath(Dir, 'src'), 'hub_server.py')) then
        Exit(Dir);
      Parent := ExtractFileDir(Dir);
      if (Parent = '') or (Parent = Dir) then
        Break;
      Dir := Parent;
    end;
  end;
begin
  Result := SearchUp(StartDir);
  if Result = '' then
    Result := SearchUp(GetCurrentDir);
end;

function FindPythonOnPath(const AExe: string): string;
var
  Paths, Dir, Candidate: string;
  P: Integer;
begin
  Result := '';
  Paths := GetEnvironmentVariable('PATH');
  while Paths <> '' do
  begin
    P := Pos(';', Paths);
    if P > 0 then
    begin
      Dir := Copy(Paths, 1, P - 1);
      Delete(Paths, 1, P);
    end
    else
    begin
      Dir := Paths;
      Paths := '';
    end;
    Dir := StringReplace(Trim(Dir), '"', '', [rfReplaceAll]);
    if Dir = '' then
      Continue;
    Candidate := IncludeTrailingPathDelimiter(Dir) + AExe;
    if FileExists(Candidate) then
      Exit(Candidate);
  end;
end;

function FindPythonExe: string;
var
  EnvValue, SysDrive, ExeDir, Candidate: string;
  I: Integer;
begin
  EnvValue := GetEnvironmentVariable('Z_AGENTHUB_PYTHON');
  if (EnvValue <> '') and FileExists(EnvValue) then
    Exit(EnvValue);
  // Z-Studio installer layout: <app>\agenthub\bin\ZAgentHub.Desktop.exe with
  // the bundled Python at <app>\tools\python\python.exe. Accept the exe being
  // one or two levels deep so portable copies also work.
  ExeDir := ExtractFileDir(ParamStr(0));
  for I := 0 to 4 do
  begin
    case I of
      0: Candidate := JoinPath(ExeDir, 'python.exe');
      1: Candidate := JoinPath(JoinPath(ExeDir, '..'), 'python') + '\python.exe';
      2: Candidate := JoinPath(JoinPath(JoinPath(ExeDir, '..'), '..'), 'tools\python\python.exe');
      3: Candidate := JoinPath(JoinPath(ExeDir, '..'), 'tools\python\python.exe');
      4: Candidate := JoinPath(JoinPath(JoinPath(JoinPath(ExeDir, '..'), '..'), '..'), 'tools\python\python.exe');
    end;
    if FileExists(ExpandFileName(Candidate)) then
      Exit(ExpandFileName(Candidate));
  end;
  SysDrive := GetEnvironmentVariable('SystemDrive');
  if SysDrive <> '' then
  begin
    Candidate := SysDrive + '\Python314\python.exe';
    if FileExists(Candidate) then
      Exit(Candidate);
    Candidate := SysDrive + '\Python313\python.exe';
    if FileExists(Candidate) then
      Exit(Candidate);
  end;
  Candidate := FindPythonOnPath('python.exe');
  if Candidate <> '' then
    Exit(Candidate);
  Result := 'python.exe';
end;

function ResolveLocalToken(const RawToken: string): string;
var
  Name, V: string;
begin
  Name := RawToken;
  V := '';
  if Copy(Name, 1, 4) = 'env:' then
    Name := Copy(Name, 5, Length(Name) - 4);
  if Name <> '' then
    V := GetEnvironmentVariable(Name);
  if V <> '' then
    Exit(V);
  if Name = 'Z_AGENTHUB_ADMIN_TOKEN' then
    Result := LOCAL_ADMIN_TOKEN
  else if Name = 'Z_AGENTHUB_OPERATOR_TOKEN' then
    Result := LOCAL_OPERATOR_TOKEN
  else if Name = 'Z_AGENTHUB_VIEWER_TOKEN' then
    Result := LOCAL_VIEWER_TOKEN
  else if Copy(RawToken, 1, 4) <> 'env:' then
    Result := RawToken
  else
    Result := LOCAL_OPERATOR_TOKEN;
end;

function EnsureLocalConfig(const RepoRoot, ConfigPath: string; out ErrMsg: string): Boolean;
var
  ExamplePath, Text: string;
  SL: TStringList;
begin
  Result := False;
  ErrMsg := '';
  if FileExists(ConfigPath) then
    Exit(True);
  ExamplePath := JoinPath(RepoRoot, 'z_agenthub.example.json');
  if not FileExists(ExamplePath) then
  begin
    ErrMsg := '未找到示例配置：' + ExamplePath;
    Exit;
  end;
  SL := TStringList.Create;
  try
    SL.LoadFromFile(ExamplePath);
    Text := SL.Text;
  finally
    SL.Free;
  end;
  Text := StringReplace(Text, 'env:Z_AGENTHUB_ADMIN_TOKEN', LOCAL_ADMIN_TOKEN, [rfReplaceAll]);
  Text := StringReplace(Text, 'env:Z_AGENTHUB_OPERATOR_TOKEN', LOCAL_OPERATOR_TOKEN, [rfReplaceAll]);
  Text := StringReplace(Text, 'env:Z_AGENTHUB_VIEWER_TOKEN', LOCAL_VIEWER_TOKEN, [rfReplaceAll]);
  SL := TStringList.Create;
  try
    SL.Text := Text;
    try
      SL.SaveToFile(ConfigPath);
      Result := True;
    except
      on E: Exception do
        ErrMsg := '写入本地配置失败：' + E.Message;
    end;
  finally
    SL.Free;
  end;
end;

function ObjFind(Data: TJSONData; const Name: string): TJSONData;
begin
  Result := nil;
  if (Data <> nil) and (Data is TJSONObject) then
    Result := TJSONObject(Data).Find(Name);
end;

procedure LoadConfigValues(const ConfigPath: string; out Host: string; out Port: Integer;
  out Token: string; out UsedDefaultToken: Boolean);
var
  SL: TStringList;
  Root, Obj, Dep, Auth, Tok, Item, RoleNode, TokNode: TJSONData;
  TokArr: TJSONArray;
  I: Integer;
  Role, RawToken: string;
begin
  Host := DEFAULT_HOST;
  Port := DEFAULT_PORT;
  Token := LOCAL_OPERATOR_TOKEN;
  UsedDefaultToken := True;
  if not FileExists(ConfigPath) then
    Exit;
  SL := TStringList.Create;
  try
    SL.LoadFromFile(ConfigPath);
    Root := GetJSON(SL.Text);
    try
      if not (Root is TJSONObject) then
        Exit;
      Obj := Root;
      Dep := ObjFind(Obj, 'deployment');
      if (Dep <> nil) and (Dep is TJSONObject) then
      begin
        if ObjFind(Dep, 'host') <> nil then
          Host := ObjFind(Dep, 'host').AsString;
        if ObjFind(Dep, 'port') <> nil then
          Port := ObjFind(Dep, 'port').AsInteger;
      end;
      if Host = '' then
        Host := DEFAULT_HOST;
      if (Port <= 0) or (Port > 65535) then
        Port := DEFAULT_PORT;
      Auth := ObjFind(Obj, 'auth');
      if (Auth <> nil) and (Auth is TJSONObject) then
      begin
        Tok := ObjFind(Auth, 'tokens');
        if (Tok <> nil) and (Tok is TJSONArray) then
        begin
          TokArr := TJSONArray(Tok);
          // Prefer operator token for chat; fall back to admin or first token.
          for I := 0 to TokArr.Count - 1 do
          begin
            Item := TokArr.Items[I];
            if (Item = nil) or (not (Item is TJSONObject)) then
              Continue;
            RoleNode := ObjFind(Item, 'role');
            Role := '';
            if RoleNode <> nil then
              Role := RoleNode.AsString;
            TokNode := ObjFind(Item, 'token');
            RawToken := '';
            if TokNode <> nil then
              RawToken := TokNode.AsString;
            if RawToken = '' then
              Continue;
            if UsedDefaultToken then
            begin
              Token := ResolveLocalToken(RawToken);
              UsedDefaultToken := False;
            end;
            if Role = 'operator' then
            begin
              Token := ResolveLocalToken(RawToken);
              UsedDefaultToken := False;
              Break;
            end;
          end;
        end;
      end;
    finally
      Root.Free;
    end;
  finally
    SL.Free;
  end;
end;

function JsonQuote(const S: string): string;
var
  I: Integer;
  Ch: Char;
  Code: Byte;
begin
  Result := '"';
  for I := 1 to Length(S) do
  begin
    Ch := S[I];
    case Ch of
      '"': Result := Result + '\"';
      '\': Result := Result + '\\';
      #8: Result := Result + '\b';
      #9: Result := Result + '\t';
      #10: Result := Result + '\n';
      #12: Result := Result + '\f';
      #13: Result := Result + '\r';
    else
      Code := Ord(Ch);
      if Code < 32 then
        Result := Result + '\u00' + IntToHex(Code, 2)
      else
        Result := Result + Ch;
    end;
  end;
  Result := Result + '"';
end;

function ReadStreamAvailable(AStream: TStream; out Chunk: string): Boolean;
var
  Buf: array[1..8192] of Byte;
  N, Avail: LongInt;
begin
  Chunk := '';
  Result := False;
  if AStream = nil then
    Exit;
  if AStream is TInputPipeStream then
    Avail := TInputPipeStream(AStream).NumBytesAvailable
  else
    Avail := AStream.Size - AStream.Position;
  while Avail > 0 do
  begin
    if Avail > SizeOf(Buf) then
      N := SizeOf(Buf)
    else
      N := Avail;
    N := AStream.Read(Buf, N);
    if N <= 0 then
      Break;
    SetString(Chunk, PAnsiChar(@Buf[1]), N);
    Chunk := Chunk;
    Result := True;
    if AStream is TInputPipeStream then
      Avail := TInputPipeStream(AStream).NumBytesAvailable
    else
      Avail := AStream.Size - AStream.Position;
    if Result and (Chunk <> '') then
      Break;
  end;
end;

function HttpRequest(const Method, URL, Token, Body: string; out RespBody: string;
  out StatusCode: Integer; out ErrMsg: string): Boolean;
var
  Client: TFPHTTPClient;
  ReqStream, RespStream: TStringStream;
  Allowed: array[0..9] of Integer;
begin
  Result := False;
  RespBody := '';
  StatusCode := 0;
  ErrMsg := '';
  Client := TFPHTTPClient.Create(nil);
  RespStream := TStringStream.Create('');
  ReqStream := nil;
  try
    try
      Client.ConnectTimeout := 1500;
      Client.IOTimeout := 4000;
      Client.AllowRedirect := True;
      Client.RequestHeaders.Values['Accept'] := 'application/json';
      if Token <> '' then
        Client.RequestHeaders.Values['Authorization'] := 'Bearer ' + Token;
      if Body <> '' then
      begin
        Client.RequestHeaders.Values['Content-Type'] := 'application/json';
        ReqStream := TStringStream.Create(Body);
        Client.RequestBody := ReqStream;
      end;
      Allowed[0] := 200; Allowed[1] := 201; Allowed[2] := 202; Allowed[3] := 204;
      Allowed[4] := 400; Allowed[5] := 401; Allowed[6] := 403; Allowed[7] := 404;
      Allowed[8] := 409; Allowed[9] := 500;
      Client.HTTPMethod(Method, URL, RespStream, Allowed);
      StatusCode := Client.ResponseStatusCode;
      RespBody := RespStream.DataString;
      Result := True;
    except
      on E: Exception do
        ErrMsg := E.Message;
    end;
  finally
    Client.RequestBody := nil;
    ReqStream.Free;
    RespStream.Free;
    Client.Free;
  end;
end;

function JsonGetString(const JsonText, Path: string): string;
var
  Data, Node: TJSONData;
begin
  Result := '';
  try
    Data := GetJSON(JsonText);
    try
      Node := Data.FindPath(Path);
      if (Node <> nil) and (Node.JSONType <> jtNull) then
        Result := Node.AsString;
    finally
      Data.Free;
    end;
  except
    Result := '';
  end;
end;

function JsonGetBool(const JsonText, Path: string; Default: Boolean): Boolean;
var
  Data, Node: TJSONData;
  S: string;
begin
  Result := Default;
  try
    Data := GetJSON(JsonText);
    try
      Node := Data.FindPath(Path);
      if (Node = nil) or (Node.JSONType = jtNull) then
        Exit;
      if Node.JSONType = jtBoolean then
        Exit(Node.AsBoolean);
      S := LowerCase(Trim(Node.AsString));
      if (S = '1') or (S = 'true') or (S = 'yes') or (S = 'on') or (S = 'y') then
        Result := True
      else if (S = '0') or (S = 'false') or (S = 'no') or (S = 'off') or (S = 'n') or (S = '') then
        Result := False;
    finally
      Data.Free;
    end;
  except
    Result := Default;
  end;
end;

function CheckPythonConfig(const RepoRoot, PythonExe, ConfigPath: string; out Detail: string): Boolean;
var
  Proc: TProcess;
  OutText, Chunk: string;
  ScriptPath: string;
  WaitCount: Integer;
begin
  Result := False;
  Detail := '';
  ScriptPath := JoinPath(JoinPath(RepoRoot, 'src'), 'z_agenthub.py');
  if not FileExists(ScriptPath) then
  begin
    Detail := '未找到脚本：' + ScriptPath;
    Exit;
  end;
  Proc := TProcess.Create(nil);
  try
    Proc.Executable := PythonExe;
    Proc.CurrentDirectory := RepoRoot;
    Proc.Parameters.Add('-X');
    Proc.Parameters.Add('utf8');
    Proc.Parameters.Add(ScriptPath);
    Proc.Parameters.Add('--config');
    Proc.Parameters.Add(ConfigPath);
    Proc.Parameters.Add('--check');
    Proc.Options := [poNoConsole, poUsePipes, poStderrToOutPut];
    try
      Proc.Execute;
    except
      on E: Exception do
      begin
        Detail := '无法执行 Python：' + E.Message;
        Exit;
      end;
    end;
    OutText := '';
    WaitCount := 0;
    while (Proc.Running or (Proc.Output.NumBytesAvailable > 0)) and (WaitCount < 300) do
    begin
      if ReadStreamAvailable(Proc.Output, Chunk) then
      begin
        if Length(OutText) < MAX_CAPTURE then
          OutText := OutText + Chunk;
      end;
      if Proc.Running then
        Sleep(50);
      Inc(WaitCount);
    end;
    if Proc.Running then
      Proc.Terminate(1);
    Detail := Trim(OutText);
    Result := (not Proc.Running) and (Proc.ExitStatus = 0);
  finally
    Proc.Free;
  end;
end;

function CreateSession(const BaseURL, Token, Agent: string; out SessionId, ErrMsg: string): Boolean;
var
  Body, Resp: string;
  Code: Integer;
begin
  Result := False;
  SessionId := '';
  ErrMsg := '';
  Body := '{"agent":' + JsonQuote(Agent) + '}';
  if not HttpRequest('POST', BaseURL + '/api/sessions', Token, Body, Resp, Code, ErrMsg) then
    Exit;
  if (Code < 200) or (Code >= 300) then
  begin
    ErrMsg := '创建会话失败 HTTP ' + IntToStr(Code) + '：' + Trim(Resp);
    Exit;
  end;
  SessionId := JsonGetString(Resp, 'session.id');
  if SessionId = '' then
  begin
    ErrMsg := '创建会话响应缺少 session.id：' + Trim(Resp);
    Exit;
  end;
  Result := True;
end;

function SendSessionMessage(const BaseURL, Token, SessionId, Agent, Message: string;
  out TaskId, ErrMsg: string): Boolean;
var
  Body, Resp: string;
  Code: Integer;
begin
  Result := False;
  TaskId := '';
  ErrMsg := '';
  Body := '{"message":' + JsonQuote(Message) + ',"agent":' + JsonQuote(Agent) + ',"wait":false}';
  if not HttpRequest('POST', BaseURL + '/api/sessions/' + SessionId + '/messages', Token, Body, Resp, Code, ErrMsg) then
    Exit;
  if (Code < 200) or (Code >= 300) then
  begin
    ErrMsg := '发送消息失败 HTTP ' + IntToStr(Code) + '：' + Trim(Resp);
    Exit;
  end;
  TaskId := JsonGetString(Resp, 'task_id');
  if TaskId = '' then
    TaskId := JsonGetString(Resp, 'task.id');
  if TaskId = '' then
  begin
    ErrMsg := '发送消息响应缺少 task_id：' + Trim(Resp);
    Exit;
  end;
  Result := True;
end;

function FetchTask(const BaseURL, Token, TaskId: string; out Info: TChatTaskInfo;
  out ErrMsg: string): Boolean;
var
  Resp: string;
  Code: Integer;
begin
  Result := False;
  Info.TaskId := TaskId;
  Info.Status := '';
  Info.Answer := '';
  Info.ErrorText := '';
  ErrMsg := '';
  if not HttpRequest('GET', BaseURL + '/api/tasks/' + TaskId, Token, '', Resp, Code, ErrMsg) then
    Exit;
  if (Code < 200) or (Code >= 300) then
  begin
    ErrMsg := '查询任务失败 HTTP ' + IntToStr(Code) + '：' + Trim(Resp);
    Exit;
  end;
  Info.Status := JsonGetString(Resp, 'status');
  Info.Answer := JsonGetString(Resp, 'result.answer');
  Info.ErrorText := JsonGetString(Resp, 'error');
  Result := True;
end;

function IsTerminalStatus(const Status: string): Boolean;
begin
  Result := (Status = 'succeeded') or (Status = 'failed') or (Status = 'cancelled');
end;

end.