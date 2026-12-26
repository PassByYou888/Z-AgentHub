unit ZSearch.Http;

{ Minimal thread-friendly HTTP(S) client over the Windows WinHTTP runtime,
  dynamically loaded so the tool ships with zero external libraries. }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes
  {$IFDEF MSWINDOWS}, Windows{$ENDIF};

type
  THttpResponse = record
    OK: Boolean;
    Status: Integer;
    Body: RawByteString;
    ContentType: string;
    Err: string;
  end;

const
  DEFAULT_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36';
  MOBILE_UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';

function HttpGet(const Url: string; const ExtraHeaders: array of string; TimeoutMs: Integer = 20000;
  MaxBytes: Integer = 1500000): THttpResponse;
function HttpPostJson(const Url, JsonBody, ApiKey: string; TimeoutMs: Integer = 60000;
  MaxBytes: Integer = 4000000): THttpResponse;
function DecodeBodyText(const Raw: RawByteString; const ContentType: string): string;
function Utf8ToWide(const S: string): UnicodeString;
function WideToUtf8(const W: UnicodeString): string;

implementation

{$IFDEF MSWINDOWS}

type
  THINTERNET = Pointer;
  TWinHttpOpen = function(pszAgent: PWideChar; dwAccessType: DWORD;
    pszProxyWide: PWideChar; pszProxyBypassWide: PWideChar; dwFlags: DWORD): THINTERNET; stdcall;
  TWinHttpConnect = function(hSession: THINTERNET; pszServerName: PWideChar;
    nServerPort: Word; dwReserved: DWORD): THINTERNET; stdcall;
  TWinHttpOpenRequest = function(hConnect: THINTERNET; pszVerb: PWideChar;
    pszObjectName: PWideChar; pszVersion: PWideChar; pszReferrer: PWideChar;
    pplszAcceptTypes: Pointer; dwFlags: DWORD): THINTERNET; stdcall;
  TWinHttpSetTimeouts = function(hInternet: THINTERNET; nResolveTimeout, nConnectTimeout,
    nSendTimeout, nReceiveTimeout: Integer): BOOL; stdcall;
  TWinHttpSendRequest = function(hRequest: THINTERNET; lpszHeaders: PWideChar;
    dwHeadersLength: DWORD; lpOptional: Pointer; dwOptionalLength: DWORD;
    dwTotalLength: DWORD; dwContext: DWORD_PTR): BOOL; stdcall;
  TWinHttpReceiveResponse = function(hRequest: THINTERNET; lpReserved: Pointer): BOOL; stdcall;
  TWinHttpQueryHeaders = function(hRequest: THINTERNET; dwInfoLevel: DWORD;
    pwszName: PWideChar; lpBuffer: Pointer; var lpdwBufferLength: DWORD;
    var lpdwIndex: DWORD): BOOL; stdcall;
  TWinHttpQueryDataAvailable = function(hRequest: THINTERNET;
    var lpdwNumberOfBytesAvailable: DWORD): BOOL; stdcall;
  TWinHttpReadData = function(hRequest: THINTERNET; lpBuffer: Pointer;
    dwNumberOfBytesToRead: DWORD; var lpdwNumberOfBytesRead: DWORD): BOOL; stdcall;
  TWinHttpCloseHandle = function(hInternet: THINTERNET): BOOL; stdcall;
  TWinHttpSetOption = function(hInternet: THINTERNET; dwOption: DWORD;
    lpBuffer: Pointer; dwBufferLength: DWORD): BOOL; stdcall;

var
  GLib: HMODULE = 0;
  GInitLock: TRTLCriticalSection;
  GOpen: TWinHttpOpen = nil;
  GConnect: TWinHttpConnect = nil;
  GOpenRequest: TWinHttpOpenRequest = nil;
  GSetTimeouts: TWinHttpSetTimeouts = nil;
  GSend: TWinHttpSendRequest = nil;
  GReceive: TWinHttpReceiveResponse = nil;
  GQueryHeaders: TWinHttpQueryHeaders = nil;
  GDataAvailable: TWinHttpQueryDataAvailable = nil;
  GReadData: TWinHttpReadData = nil;
  GClose: TWinHttpCloseHandle = nil;
  GSetOption: TWinHttpSetOption = nil;

function EnsureWinHttp(out Err: string): Boolean;
begin
  Result := False;
  Err := '';
  if GLib <> 0 then Exit(True);
  EnterCriticalSection(GInitLock);
  try
    if GLib = 0 then
    begin
      GLib := LoadLibrary('winhttp.dll');
      if GLib = 0 then
      begin
        Err := 'winhttp.dll 无法加载';
        Exit;
      end;
      GOpen := TWinHttpOpen(GetProcAddress(GLib, 'WinHttpOpen'));
      GConnect := TWinHttpConnect(GetProcAddress(GLib, 'WinHttpConnect'));
      GOpenRequest := TWinHttpOpenRequest(GetProcAddress(GLib, 'WinHttpOpenRequest'));
      GSetTimeouts := TWinHttpSetTimeouts(GetProcAddress(GLib, 'WinHttpSetTimeouts'));
      GSend := TWinHttpSendRequest(GetProcAddress(GLib, 'WinHttpSendRequest'));
      GReceive := TWinHttpReceiveResponse(GetProcAddress(GLib, 'WinHttpReceiveResponse'));
      GQueryHeaders := TWinHttpQueryHeaders(GetProcAddress(GLib, 'WinHttpQueryHeaders'));
      GDataAvailable := TWinHttpQueryDataAvailable(GetProcAddress(GLib, 'WinHttpQueryDataAvailable'));
      GReadData := TWinHttpReadData(GetProcAddress(GLib, 'WinHttpReadData'));
      GClose := TWinHttpCloseHandle(GetProcAddress(GLib, 'WinHttpCloseHandle'));
      GSetOption := TWinHttpSetOption(GetProcAddress(GLib, 'WinHttpSetOption'));
      if (GOpen = nil) or (GConnect = nil) or (GOpenRequest = nil) or (GSend = nil) or
         (GReceive = nil) or (GQueryHeaders = nil) or (GDataAvailable = nil) or
         (GReadData = nil) or (GClose = nil) then
      begin
        Err := 'winhttp.dll 缺少必要导出';
        Exit;
      end;
    end;
  finally
    LeaveCriticalSection(GInitLock);
  end;
  Result := True;
end;

function Utf8ToWide(const S: string): UnicodeString;
var
  N: Integer;
begin
  Result := '';
  if S = '' then Exit;
  N := MultiByteToWideChar(CP_UTF8, 0, PAnsiChar(S), Length(S), nil, 0);
  if N <= 0 then Exit;
  SetLength(Result, N);
  MultiByteToWideChar(CP_UTF8, 0, PAnsiChar(S), Length(S), PWideChar(Result), N);
end;

function WideToUtf8(const W: UnicodeString): string;
var
  N: Integer;
  T: AnsiString;
begin
  Result := '';
  if W = '' then Exit;
  N := WideCharToMultiByte(CP_UTF8, 0, PWideChar(W), Length(W), nil, 0, nil, nil);
  if N <= 0 then Exit;
  SetLength(T, N);
  WideCharToMultiByte(CP_UTF8, 0, PWideChar(W), Length(W), PAnsiChar(T), N, nil, nil);
  Result := T;
end;

function ParseUrl(const Url: string; out Host, Path: string; out Port: Word;
  out IsHttps: Boolean; out Err: string): Boolean;
var
  Rest, Scheme, HostPort, Tail: string;
  P, Q, CPort: Integer;
begin
  Result := False;
  Err := '';
  Host := '';
  Path := '/';
  Port := 80;
  IsHttps := False;
  Rest := Trim(Url);
  P := Pos('://', Rest);
  if P <= 0 then
  begin
    Err := '无效 URL';
    Exit;
  end;
  Scheme := LowerCase(Copy(Rest, 1, P - 1));
  if (Scheme <> 'http') and (Scheme <> 'https') then
  begin
    Err := '不支持的 URL 协议：' + Scheme;
    Exit;
  end;
  IsHttps := Scheme = 'https';
  if IsHttps then Port := 443;
  Rest := Copy(Rest, P + 3, MaxInt);
  Q := Pos('/', Rest);
  if Q > 0 then
  begin
    HostPort := Copy(Rest, 1, Q - 1);
    Tail := Copy(Rest, Q, MaxInt);
  end
  else
  begin
    HostPort := Rest;
    Tail := '/';
  end;
  CPort := Pos(':', HostPort);
  if CPort > 0 then
  begin
    Host := Copy(HostPort, 1, CPort - 1);
    Port := Word(StrToIntDef(Copy(HostPort, CPort + 1, MaxInt), Port));
  end
  else
    Host := HostPort;
  if Host = '' then
  begin
    Err := 'URL 主机为空';
    Exit;
  end;
  Path := Tail;
  Result := True;
end;

function QueryStatus(hReq: THINTERNET): Integer;
var
  Code: DWORD;
  Len, Idx: DWORD;
begin
  Code := 0;
  Len := SizeOf(Code);
  Idx := 0;
  if GQueryHeaders(hReq, 19 or $20000000, nil, @Code, Len, Idx) then
    Result := Integer(Code)
  else
    Result := 0;
end;

function QueryHeaderText(hReq: THINTERNET; InfoLevel: DWORD): string;
var
  Buf: array of WideChar;
  Len, Idx: DWORD;
  W: UnicodeString;
begin
  Len := 2048;
  SetLength(Buf, Len div SizeOf(WideChar));
  Idx := 0;
  if GQueryHeaders(hReq, InfoLevel, nil, @Buf[0], Len, Idx) then
  begin
    SetLength(W, Len div SizeOf(WideChar));
    if Len > 0 then
      Move(Buf[0], W[1], Len);
    Result := Trim(WideToUtf8(W));
  end
  else
    Result := '';
end;

function MergeHeaders(const Extra: array of string; const Defaults: TStringArray): string;
var
  Lines: TStringList;
  I, P: Integer;
  HName, HLine, ExistingName: string;

  procedure AddOrReplace(const Line: string);
  var
    J, Q: Integer;
    N: string;
  begin
    Q := Pos(':', Line);
    if Q <= 0 then Exit;
    N := LowerCase(Trim(Copy(Line, 1, Q - 1)));
    for J := 0 to Lines.Count - 1 do
    begin
      P := Pos(':', Lines[J]);
      if P > 0 then
      begin
        ExistingName := LowerCase(Trim(Copy(Lines[J], 1, P - 1)));
        if ExistingName = N then
        begin
          Lines[J] := Line;
          Exit;
        end;
      end;
    end;
    Lines.Add(Line);
  end;

begin
  Lines := TStringList.Create;
  try
    for I := 0 to High(Defaults) do
      if Pos(':', Defaults[I]) > 0 then
        Lines.Add(Defaults[I]);
    for I := 0 to High(Extra) do
      if Trim(Extra[I]) <> '' then
        AddOrReplace(Trim(Extra[I]));
    Result := '';
    for I := 0 to Lines.Count - 1 do
    begin
      if I > 0 then Result := Result + #13#10;
      Result := Result + Lines[I];
    end;
  finally
    Lines.Free;
  end;
end;

function RawRequest(const Verb, Url, Body: string; const ExtraHeaders: array of string;
  TimeoutMs, MaxBytes: Integer): THttpResponse;
var
  Host, Path: string;
  Port: Word;
  IsHttps: Boolean;
  Err, HdrText: string;
  Session, Conn, Req: THINTERNET;
  WVerb, WHost, WPath, WHdr: UnicodeString;
  Flags: DWORD;
  Buf: array[0..32767] of Byte;
  Avail, Got: DWORD;
  Status, Total: Integer;
  BodyPtr: Pointer;
  BodyLen: DWORD;
  Defs: TStringArray;
  Tmp: RawByteString;
begin
  Result.OK := False;
  Result.Status := 0;
  Result.Body := '';
  Result.ContentType := '';
  Result.Err := '';
  if not ParseUrl(Url, Host, Path, Port, IsHttps, Err) then
  begin
    Result.Err := Err;
    Exit;
  end;
  if not EnsureWinHttp(Err) then
  begin
    Result.Err := Err;
    Exit;
  end;
  Session := nil;
  Conn := nil;
  Req := nil;
  try
    Session := GOpen(PWideChar(UnicodeString('ZSearchStudio/1.0 (+https://zpascal.net)')), 0, nil, nil, 0);
    if Session = nil then
    begin
      Result.Err := 'WinHttpOpen 失败：' + IntToStr(GetLastError);
      Exit;
    end;
    if Assigned(GSetTimeouts) then
      GSetTimeouts(Session, TimeoutMs, TimeoutMs, TimeoutMs, TimeoutMs);
    WHost := Utf8ToWide(Host);
    Conn := GConnect(Session, PWideChar(WHost), Port, 0);
    if Conn = nil then
    begin
      Result.Err := '无法连接：' + Host + '（' + IntToStr(GetLastError) + '）';
      Exit;
    end;
    WVerb := Utf8ToWide(Verb);
    WPath := Utf8ToWide(Path);
    Flags := 0;
    if IsHttps then Flags := $00800000;
    Req := GOpenRequest(Conn, PWideChar(WVerb), PWideChar(WPath), nil, nil, nil, Flags);
    if Req = nil then
    begin
      Result.Err := 'WinHttpOpenRequest 失败：' + IntToStr(GetLastError);
      Exit;
    end;
    { Re-enable automatic redirects (WinHTTP default) and accept all certs on old systems. }
    if Assigned(GSetOption) then
    begin
      { WINHTTP_OPTION_REDIRECT_POLICY = 88, WINHTTP_OPTION_REDIRECT_POLICY_ALWAYS = 0 }
      Flags := 0;
      GSetOption(Req, 88, @Flags, SizeOf(Flags));
    end;
    SetLength(Defs, 4);
    Defs[0] := 'User-Agent: ' + DEFAULT_UA;
    Defs[1] := 'Accept: text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8';
    Defs[2] := 'Accept-Language: zh-CN,zh;q=0.9,en;q=0.8';
    Defs[3] := 'Accept-Encoding: identity';
    HdrText := MergeHeaders(ExtraHeaders, Defs);
    WHdr := Utf8ToWide(HdrText);
    BodyLen := Length(Body);
    BodyPtr := nil;
    if BodyLen > 0 then BodyPtr := PAnsiChar(Body);
    if (Verb = 'POST') or (BodyLen > 0) then
    begin
      if not GSend(Req, PWideChar(WHdr), DWORD(-1), BodyPtr, BodyLen, BodyLen, 0) then
      begin
        Result.Err := 'WinHttpSendRequest 失败：' + IntToStr(GetLastError);
        Exit;
      end;
    end
    else
    begin
      if not GSend(Req, PWideChar(WHdr), DWORD(-1), nil, 0, 0, 0) then
      begin
        Result.Err := 'WinHttpSendRequest 失败：' + IntToStr(GetLastError);
        Exit;
      end;
    end;
    if not GReceive(Req, nil) then
    begin
      Result.Err := 'WinHttpReceiveResponse 失败：' + IntToStr(GetLastError);
      Exit;
    end;
    Status := QueryStatus(Req);
    Result.Status := Status;
    Result.ContentType := QueryHeaderText(Req, 1);
    Total := 0;
    repeat
      Avail := 0;
      if not GDataAvailable(Req, Avail) then
      begin
        Result.Err := 'WinHttpQueryDataAvailable 失败：' + IntToStr(GetLastError);
        Exit;
      end;
      if Avail = 0 then Break;
      repeat
        Got := 0;
        if not GReadData(Req, @Buf[0], SizeOf(Buf), Got) then
        begin
          Result.Err := 'WinHttpReadData 失败：' + IntToStr(GetLastError);
          Exit;
        end;
        if Got = 0 then Break;
        if Total + Integer(Got) > MaxBytes then
          Got := MaxBytes - Total;
        if Got > 0 then
        begin
          SetLength(Tmp, Got);
          Move(Buf[0], Tmp[1], Got);
          Result.Body := Result.Body + Tmp;
          Inc(Total, Integer(Got));
        end;
      until (Got < SizeOf(Buf)) or (Total >= MaxBytes);
    until (Avail = 0) or (Total >= MaxBytes);
    Result.OK := True;
  finally
    if Req <> nil then GClose(Req);
    if Conn <> nil then GClose(Conn);
    if Session <> nil then GClose(Session);
  end;
end;

function DecodeWithCodePage(const Raw: RawByteString; CodePage: UINT): string;
var
  N, M: Integer;
  W: UnicodeString;
  T: AnsiString;
begin
  Result := '';
  if Raw = '' then Exit;
  N := MultiByteToWideChar(CodePage, 0, PAnsiChar(Raw), Length(Raw), nil, 0);
  if N <= 0 then
  begin
    Result := Raw;
    Exit;
  end;
  SetLength(W, N);
  MultiByteToWideChar(CodePage, 0, PAnsiChar(Raw), Length(Raw), PWideChar(W), N);
  M := WideCharToMultiByte(CP_UTF8, 0, PWideChar(W), N, nil, 0, nil, nil);
  if M <= 0 then
  begin
    Result := Raw;
    Exit;
  end;
  SetLength(T, M);
  WideCharToMultiByte(CP_UTF8, 0, PWideChar(W), N, PAnsiChar(T), M, nil, nil);
  Result := T;
end;

{$ELSE}

function RawRequestDummy: Boolean;
begin
  Result := False;
end;

{$ENDIF}

function HttpGet(const Url: string; const ExtraHeaders: array of string; TimeoutMs: Integer = 20000;
  MaxBytes: Integer = 1500000): THttpResponse;
begin
{$IFDEF MSWINDOWS}
  Result := RawRequest('GET', Url, '', ExtraHeaders, TimeoutMs, MaxBytes);
{$ELSE}
  Result.OK := False;
  Result.Err := '仅支持 Windows WinHTTP';
{$ENDIF}
end;

function HttpPostJson(const Url, JsonBody, ApiKey: string; TimeoutMs: Integer = 60000;
  MaxBytes: Integer = 4000000): THttpResponse;
var
  Hdrs: array of string;
begin
  SetLength(Hdrs, 2);
  Hdrs[0] := 'Content-Type: application/json; charset=utf-8';
  Hdrs[1] := 'Accept: application/json';
  if Trim(ApiKey) <> '' then
  begin
    SetLength(Hdrs, 3);
    Hdrs[2] := 'Authorization: Bearer ' + Trim(ApiKey);
  end;
{$IFDEF MSWINDOWS}
  Result := RawRequest('POST', Url, JsonBody, Hdrs, TimeoutMs, MaxBytes);
{$ELSE}
  Result.OK := False;
  Result.Err := '仅支持 Windows WinHTTP';
{$ENDIF}
end;

function DecodeBodyText(const Raw: RawByteString; const ContentType: string): string;
var
  Low, Head: string;
  P: Integer;
  Charset: string;
begin
  Low := LowerCase(ContentType);
  Charset := '';
  P := Pos('charset=', Low);
  if P > 0 then
  begin
    Charset := LowerCase(Trim(Copy(Low, P + 8, 24)));
    P := Pos(';', Charset);
    if P > 0 then Charset := Copy(Charset, 1, P - 1);
    Charset := StringReplace(Charset, '"', '', [rfReplaceAll]);
    Charset := StringReplace(Charset, '''', '', [rfReplaceAll]);
    Charset := Trim(Charset);
  end;
  if Charset = '' then
  begin
    Head := LowerCase(Copy(string(Raw), 1, 4096));
    P := Pos('charset=', Head);
    if P > 0 then
    begin
      Charset := Copy(Head, P + 8, 20);
      P := Pos('"', Charset);
      if P > 0 then Charset := Copy(Charset, 1, P - 1);
      P := Pos('''', Charset);
      if P > 0 then Charset := Copy(Charset, 1, P - 1);
      P := Pos('>', Charset);
      if P > 0 then Charset := Copy(Charset, 1, P - 1);
      P := Pos(' ', Charset);
      if P > 0 then Charset := Copy(Charset, 1, P - 1);
      P := Pos('/', Charset);
      if P > 0 then Charset := Copy(Charset, 1, P - 1);
      Charset := Trim(Charset);
    end;
  end;
  { Strip UTF-8 BOM }
  if (Length(Raw) >= 3) and (Raw[1] = #$EF) and (Raw[2] = #$BB) and (Raw[3] = #$BF) then
    Head := Copy(string(Raw), 4, MaxInt)
  else
    Head := string(Raw);
  if (Charset = 'gbk') or (Charset = 'gb2312') or (Charset = 'gb18030') or (Charset = 'x-gbk') then
  begin
{$IFDEF MSWINDOWS}
    Result := DecodeWithCodePage(Head, 936);
{$ELSE}
    Result := Head;
{$ENDIF}
    Exit;
  end;
  Result := Head;   { UTF-8 / ASCII / unknown: keep bytes as UTF-8 }
end;

initialization
  InitCriticalSection(GInitLock);

finalization
  DoneCriticalSection(GInitLock);

end.