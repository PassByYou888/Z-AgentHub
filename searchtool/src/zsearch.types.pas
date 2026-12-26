unit ZSearch.Types;

{ Shared data types and portable JSON configuration for ZSearch Studio. }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes, fpjson, jsonparser;

type
  TStringArray = array of string;

  TModelProvider = (mpLocal, mpDeepSeek, mpOff);

  TSearchItem = record
    Title: string;
    Url: string;
    Snippet: string;
    Engine: string;
    Kind: string;        // web / api / magnet
    Magnet: string;
    InfoHash: string;
    Size: string;
    Rank: Integer;
    RrfScore: Double;
    Score: Double;
    Cat: string;         // 信息 / 文档 / 文件 / 电影 / 视频 / 软件 / 其他
    CatReason: string;
    Matched: Boolean;
    BlockReason: string;
    Excerpt: string;     // best crawled chunk around query
    CrawlNote: string;
    PageTitle: string;
  end;
  TSearchItemArray = array of TSearchItem;

  TFilterRules = record
    IncludeWords: TStringArray;  // at least one must appear when not empty
    ExcludeWords: TStringArray;  // any match blocks the item
    MinScore: Double;
    UseAiFilter: Boolean;
    UseFeedback: Boolean;
  end;

  TSearchConfig = record
    Provider: TModelProvider;
    LocalBaseUrl: string;
    LocalModel: string;
    DeepSeekBaseUrl: string;
    DeepSeekModel: string;
    DeepSeekApiKey: string;
    Engines: TStringArray;
    TimeoutSec: Integer;
    FetchTimeoutSec: Integer;
    MaxPerEngine: Integer;
    FetchTopN: Integer;
    MaxVariants: Integer;
    BaiduCookie: string;
    GithubToken: string;
    Theme: string;               // light / dark
    Filter: TFilterRules;
  end;

  TFeedbackEntry = record
    Url: string;
    Title: string;
    Domain: string;
    Verdict: string;   // up / down
    Query: string;
    Time: string;
  end;
  TFeedbackEntryArray = array of TFeedbackEntry;

const
  PROVIDER_LOCAL = 0;
  PROVIDER_DEEPSEEK = 1;
  PROVIDER_OFF = 2;

  DEFAULT_LOCAL_URL = 'http://127.0.0.1:1234/v1';
  DEFAULT_LOCAL_MODEL = 'qwen3-4b-instruct-2507';
  DEFAULT_DEEPSEEK_URL = 'https://api.deepseek.com/v1';
  DEFAULT_DEEPSEEK_MODEL = 'deepseek-chat';

function DefaultConfig: TSearchConfig;
function ConfigPath: string;
function FeedbackPath: string;
function LoadConfig: TSearchConfig;
procedure SaveConfig(const Cfg: TSearchConfig);
function ProviderName(P: TModelProvider): string;
function ProviderCode(P: TModelProvider): string;
function ParseProvider(const S: string): TModelProvider;
function SplitWords(const S: string): TStringArray;
function SplitComma(const S: string): TStringArray;
function JoinWords(const A: TStringArray; const Sep: string = ' '): string;
function LoadFeedback: TFeedbackEntryArray;
procedure SaveFeedback(const Entries: TFeedbackEntryArray);
procedure AppendFeedback(const Entry: TFeedbackEntry);
function JsonEscape(const S: string): string;
function JsonStrArray(const A: TStringArray): string;
function EngineEnabled(const Cfg: TSearchConfig; const Name: string): Boolean;

var
  GBootLogPath: string = '';
procedure BootLog(const S: string);

implementation

procedure BootLog(const S: string);
var
  L: TStringList;
begin
  if GBootLogPath = '' then Exit;
  L := TStringList.Create;
  try
    try
      if FileExists(GBootLogPath) then L.LoadFromFile(GBootLogPath);
      L.Add(FormatDateTime('hh:nn:ss.zzz', Now) + ' ' + S);
      L.SaveToFile(GBootLogPath);
    except
    end;
  finally
    L.Free;
  end;
end;

function DefaultConfig: TSearchConfig;
begin
  Result := Default(TSearchConfig);
  Result.Provider := mpLocal;
  Result.LocalBaseUrl := DEFAULT_LOCAL_URL;
  Result.LocalModel := DEFAULT_LOCAL_MODEL;
  Result.DeepSeekBaseUrl := DEFAULT_DEEPSEEK_URL;
  Result.DeepSeekModel := DEFAULT_DEEPSEEK_MODEL;
  Result.DeepSeekApiKey := '';
  SetLength(Result.Engines, 0);
  Result.Engines := SplitComma('bing,so360,quark,baidu,duckduckgo,github,arxiv,hackernews,stackoverflow,limetorrents,magnet_meta');
  Result.TimeoutSec := 20;
  Result.FetchTimeoutSec := 15;
  Result.MaxPerEngine := 8;
  Result.FetchTopN := 4;
  Result.MaxVariants := 3;
  Result.BaiduCookie := '';
  Result.GithubToken := '';
  Result.Theme := 'light';
  Result.Filter.IncludeWords := nil;
  Result.Filter.ExcludeWords := SplitWords('广告 推广 优惠券 领红包');
  Result.Filter.MinScore := 0.15;
  Result.Filter.UseAiFilter := True;
  Result.Filter.UseFeedback := True;
end;

function ExeDir: string;
begin
  Result := ExtractFileDir(ExpandFileName(ParamStr(0)));
end;

function ConfigPath: string;
begin
  Result := IncludeTrailingPathDelimiter(ExeDir) + 'zsearch.config.json';
end;

function FeedbackPath: string;
begin
  Result := IncludeTrailingPathDelimiter(ExeDir) + 'zsearch.feedback.json';
end;

function Utf8SeqLenAt(const S: string; I: Integer): Integer;
var
  B: Byte;
  K, Need: Integer;
begin
  Result := 0;
  if (I < 1) or (I > Length(S)) then Exit;
  B := Ord(S[I]);
  if B < $80 then Exit(1);
  if (B and $E0) = $C0 then Need := 2
  else if (B and $F0) = $E0 then Need := 3
  else if (B and $F8) = $F0 then Need := 4
  else Exit(0);
  if I + Need - 1 > Length(S) then Exit(0);
  for K := 1 to Need - 1 do
    if (Ord(S[I + K]) and $C0) <> $80 then Exit(0);
  Result := Need;
end;

function JsonEscape(const S: string): string;
var
  I, N: Integer;
  C: Char;
begin
  Result := '';
  I := 1;
  while I <= Length(S) do
  begin
    C := S[I];
    if Ord(C) < $80 then
    begin
      case C of
        '"': Result := Result + '\"';
        '\': Result := Result + '\\';
        #8: Result := Result + '\b';
        #9: Result := Result + '\t';
        #10: Result := Result + '\n';
        #12: Result := Result + '\f';
        #13: Result := Result + '\r';
      else
        if Ord(C) < 32 then
          Result := Result + '\u' + LowerCase(IntToHex(Ord(C), 4))
        else
          Result := Result + C;
      end;
      Inc(I);
    end
    else
    begin
      N := Utf8SeqLenAt(S, I);
      if N > 0 then
      begin
        Result := Result + Copy(S, I, N);
        Inc(I, N);
      end
      else
      begin
        Result := Result + '?';
        Inc(I);
      end;
    end;
  end;
end;

function JGetStr(Obj: TJSONObject; const Key: string; const Def: string = ''): string;
var
  D: TJSONData;
begin
  Result := Def;
  if Obj = nil then Exit;
  D := Obj.Find(Key);
  if (D <> nil) and (D.JSONType = jtString) then
    Result := D.AsString;
end;

function JGetInt(Obj: TJSONObject; const Key: string; Def: Integer): Integer;
var
  D: TJSONData;
begin
  Result := Def;
  if Obj = nil then Exit;
  D := Obj.Find(Key);
  if (D <> nil) and (D.JSONType = jtNumber) then
    Result := D.AsInteger;
end;

function JGetBool(Obj: TJSONObject; const Key: string; Def: Boolean): Boolean;
var
  D: TJSONData;
begin
  Result := Def;
  if Obj = nil then Exit;
  D := Obj.Find(Key);
  if (D <> nil) and (D.JSONType = jtBoolean) then
    Result := D.AsBoolean;
end;

function JGetArrayStrs(Obj: TJSONObject; const Key: string): TStringArray;
var
  D: TJSONData;
  I: Integer;
begin
  Result := nil;
  if Obj = nil then Exit;
  D := Obj.Find(Key);
  if (D = nil) or (D.JSONType <> jtArray) then Exit;
  for I := 0 to D.Count - 1 do
  begin
    if Trim(D.Items[I].AsString) = '' then Continue;
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := D.Items[I].AsString;
  end;
end;

function SplitWords(const S: string): TStringArray;
var
  T, Cur: string;
  I: Integer;
begin
  Result := nil;
  T := Trim(S);
  if T = '' then Exit;
  T := StringReplace(T, '，', ' ', [rfReplaceAll]);
  T := StringReplace(T, '；', ' ', [rfReplaceAll]);
  T := StringReplace(T, '、', ' ', [rfReplaceAll]);
  T := StringReplace(T, #9, ' ', [rfReplaceAll]);
  Cur := '';
  for I := 1 to Length(T) do
  begin
    if T[I] in [' ', ',', ';'] then
    begin
      if Cur <> '' then
      begin
        SetLength(Result, Length(Result) + 1);
        Result[High(Result)] := Cur;
        Cur := '';
      end;
    end
    else
      Cur := Cur + T[I];
  end;
  if Cur <> '' then
  begin
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := Cur;
  end;
end;

function SplitComma(const S: string): TStringArray;
var
  T, Cur: string;
  I: Integer;
begin
  Result := nil;
  T := Trim(S);
  if T = '' then Exit;
  T := StringReplace(T, '，', ',', [rfReplaceAll]);
  T := StringReplace(T, '；', ';', [rfReplaceAll]);
  T := StringReplace(T, #9, ' ', [rfReplaceAll]);
  Cur := '';
  for I := 1 to Length(T) do
  begin
    if T[I] in [',', ';', ' '] then
    begin
      if Cur <> '' then
      begin
        SetLength(Result, Length(Result) + 1);
        Result[High(Result)] := Cur;
        Cur := '';
      end;
    end
    else
      Cur := Cur + T[I];
  end;
  if Cur <> '' then
  begin
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := Cur;
  end;
end;

function JoinWords(const A: TStringArray; const Sep: string = ' '): string;
var
  I: Integer;
begin
  Result := '';
  for I := 0 to High(A) do
  begin
    if I > 0 then Result := Result + Sep;
    Result := Result + A[I];
  end;
end;

function ProviderName(P: TModelProvider): string;
begin
  case P of
    mpLocal: Result := '本地模型（LM Studio）';
    mpDeepSeek: Result := 'DeepSeek API';
  else
    Result := '不使用模型（规则模式）';
  end;
end;

function ProviderCode(P: TModelProvider): string;
begin
  case P of
    mpLocal: Result := 'local';
    mpDeepSeek: Result := 'deepseek';
  else
    Result := 'off';
  end;
end;

function ParseProvider(const S: string): TModelProvider;
begin
  if SameText(S, 'deepseek') then Result := mpDeepSeek
  else if SameText(S, 'off') or SameText(S, 'none') then Result := mpOff
  else Result := mpLocal;
end;

function LoadConfig: TSearchConfig;
var
  Raw: TStringList;
  D: TJSONData;
  Root, F: TJSONObject;
  P: string;
begin
  Result := DefaultConfig;
  if not FileExists(ConfigPath) then Exit;
  Raw := TStringList.Create;
  try
    Raw.LoadFromFile(ConfigPath);
    D := GetJSON(Raw.Text);
  finally
    Raw.Free;
  end;
  if D = nil then Exit;
  try
    if D is TJSONObject then
    begin
      Root := TJSONObject(D);
      P := JGetStr(Root, 'provider', 'local');
      Result.Provider := ParseProvider(P);
      Result.LocalBaseUrl := JGetStr(Root, 'local_base_url', Result.LocalBaseUrl);
      Result.LocalModel := JGetStr(Root, 'local_model', Result.LocalModel);
      Result.DeepSeekBaseUrl := JGetStr(Root, 'deepseek_base_url', Result.DeepSeekBaseUrl);
      Result.DeepSeekModel := JGetStr(Root, 'deepseek_model', Result.DeepSeekModel);
      Result.DeepSeekApiKey := JGetStr(Root, 'deepseek_api_key', '');
      Result.Engines := JGetArrayStrs(Root, 'engines');
      Result.TimeoutSec := JGetInt(Root, 'timeout_sec', Result.TimeoutSec);
      Result.FetchTimeoutSec := JGetInt(Root, 'fetch_timeout_sec', Result.FetchTimeoutSec);
      Result.MaxPerEngine := JGetInt(Root, 'max_per_engine', Result.MaxPerEngine);
      Result.FetchTopN := JGetInt(Root, 'fetch_top_n', Result.FetchTopN);
      Result.MaxVariants := JGetInt(Root, 'max_variants', Result.MaxVariants);
      Result.BaiduCookie := JGetStr(Root, 'baidu_cookie', '');
      Result.GithubToken := JGetStr(Root, 'github_token', '');
      Result.Theme := JGetStr(Root, 'theme', 'light');
      if Root.Find('filter') is TJSONObject then
      begin
        F := TJSONObject(Root.Find('filter'));
        Result.Filter.IncludeWords := JGetArrayStrs(F, 'include_words');
        Result.Filter.ExcludeWords := JGetArrayStrs(F, 'exclude_words');
        if F.Find('min_score') is TJSONNumber then
          Result.Filter.MinScore := TJSONNumber(F.Find('min_score')).AsFloat;
        Result.Filter.UseAiFilter := JGetBool(F, 'use_ai_filter', True);
        Result.Filter.UseFeedback := JGetBool(F, 'use_feedback', True);
      end;
    end;
  finally
    D.Free;
  end;
  if Result.TimeoutSec < 3 then Result.TimeoutSec := 3;
  if Result.TimeoutSec > 120 then Result.TimeoutSec := 120;
  if Result.FetchTimeoutSec < 3 then Result.FetchTimeoutSec := 3;
  if Result.MaxPerEngine < 1 then Result.MaxPerEngine := 1;
  if Result.MaxPerEngine > 30 then Result.MaxPerEngine := 30;
  if Result.FetchTopN < 0 then Result.FetchTopN := 0;
  if Result.FetchTopN > 10 then Result.FetchTopN := 10;
  if (Result.MaxVariants < 1) or (Result.MaxVariants > 5) then Result.MaxVariants := 3;
  if Length(Result.Engines) = 0 then
    Result.Engines := SplitComma('bing,so360,quark,baidu,duckduckgo,github,arxiv,hackernews,stackoverflow,limetorrents,magnet_meta');
end;

function JsonStrArray(const A: TStringArray): string;
var
  I: Integer;
begin
  if Length(A) = 0 then
  begin
    Result := '[]';
    Exit;
  end;
  Result := '[';
  for I := 0 to High(A) do
  begin
    if I > 0 then Result := Result + ', ';
    Result := Result + '"' + JsonEscape(A[I]) + '"';
  end;
  Result := Result + ']';
end;

procedure SaveConfig(const Cfg: TSearchConfig);
var
  L: TStringList;
begin
  L := TStringList.Create;
  try
    L.Add('{');
    L.Add('  "provider": "' + ProviderCode(Cfg.Provider) + '",');
    L.Add('  "local_base_url": "' + JsonEscape(Cfg.LocalBaseUrl) + '",');
    L.Add('  "local_model": "' + JsonEscape(Cfg.LocalModel) + '",');
    L.Add('  "deepseek_base_url": "' + JsonEscape(Cfg.DeepSeekBaseUrl) + '",');
    L.Add('  "deepseek_model": "' + JsonEscape(Cfg.DeepSeekModel) + '",');
    L.Add('  "deepseek_api_key": "' + JsonEscape(Cfg.DeepSeekApiKey) + '",');
    L.Add('  "engines": ' + JsonStrArray(Cfg.Engines) + ',');
    L.Add('  "timeout_sec": ' + IntToStr(Cfg.TimeoutSec) + ',');
    L.Add('  "fetch_timeout_sec": ' + IntToStr(Cfg.FetchTimeoutSec) + ',');
    L.Add('  "max_per_engine": ' + IntToStr(Cfg.MaxPerEngine) + ',');
    L.Add('  "fetch_top_n": ' + IntToStr(Cfg.FetchTopN) + ',');
    L.Add('  "max_variants": ' + IntToStr(Cfg.MaxVariants) + ',');
    L.Add('  "baidu_cookie": "' + JsonEscape(Cfg.BaiduCookie) + '",');
    L.Add('  "github_token": "' + JsonEscape(Cfg.GithubToken) + '",');
    L.Add('  "theme": "' + JsonEscape(Cfg.Theme) + '",');
    L.Add('  "filter": {');
    L.Add('    "include_words": ' + JsonStrArray(Cfg.Filter.IncludeWords) + ',');
    L.Add('    "exclude_words": ' + JsonStrArray(Cfg.Filter.ExcludeWords) + ',');
    L.Add('    "min_score": ' + FloatToStrF(Cfg.Filter.MinScore, ffGeneral, 6, 2) + ',');
    L.Add('    "use_ai_filter": ' + LowerCase(BoolToStr(Cfg.Filter.UseAiFilter, 'true', 'false')) + ',');
    L.Add('    "use_feedback": ' + LowerCase(BoolToStr(Cfg.Filter.UseFeedback, 'true', 'false')));
    L.Add('  }');
    L.Add('}');
    L.SaveToFile(ConfigPath);
  finally
    L.Free;
  end;
end;

function LoadFeedback: TFeedbackEntryArray;
var
  Raw: TStringList;
  D: TJSONData;
  I: Integer;
begin
  Result := nil;
  if not FileExists(FeedbackPath) then Exit;
  Raw := TStringList.Create;
  D := nil;
  try
    Raw.LoadFromFile(FeedbackPath);
    D := GetJSON(Raw.Text);
    if D is TJSONArray then
    begin
      SetLength(Result, D.Count);
      for I := 0 to D.Count - 1 do
        if D.Items[I] is TJSONObject then
        begin
          Result[I].Url := JGetStr(TJSONObject(D.Items[I]), 'url');
          Result[I].Title := JGetStr(TJSONObject(D.Items[I]), 'title');
          Result[I].Domain := JGetStr(TJSONObject(D.Items[I]), 'domain');
          Result[I].Verdict := JGetStr(TJSONObject(D.Items[I]), 'verdict');
          Result[I].Query := JGetStr(TJSONObject(D.Items[I]), 'query');
          Result[I].Time := JGetStr(TJSONObject(D.Items[I]), 'time');
        end;
    end;
  except
    Result := nil;
  end;
  D.Free;
  Raw.Free;
end;

procedure SaveFeedback(const Entries: TFeedbackEntryArray);
var
  L: TStringList;
  I: Integer;
begin
  L := TStringList.Create;
  try
    L.Add('[');
    for I := 0 to High(Entries) do
    begin
      L.Add('  {"url": "' + JsonEscape(Entries[I].Url) + '", "title": "' + JsonEscape(Entries[I].Title) +
        '", "domain": "' + JsonEscape(Entries[I].Domain) + '", "verdict": "' + JsonEscape(Entries[I].Verdict) +
        '", "query": "' + JsonEscape(Entries[I].Query) + '", "time": "' + JsonEscape(Entries[I].Time) + '"}' +
        BoolToStr(I < High(Entries), ',', ''));
    end;
    L.Add(']');
    L.SaveToFile(FeedbackPath);
  finally
    L.Free;
  end;
end;

procedure AppendFeedback(const Entry: TFeedbackEntry);
var
  Entries: TFeedbackEntryArray;
begin
  Entries := LoadFeedback;
  SetLength(Entries, Length(Entries) + 1);
  Entries[High(Entries)] := Entry;
  SaveFeedback(Entries);
end;

function EngineEnabled(const Cfg: TSearchConfig; const Name: string): Boolean;
var
  I: Integer;
begin
  for I := 0 to High(Cfg.Engines) do
    if SameText(Cfg.Engines[I], Name) then Exit(True);
  Result := False;
end;

end.