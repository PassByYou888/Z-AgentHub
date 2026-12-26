unit ZSearch.Llm;

{ OpenAI-compatible chat client for the search pipeline.
  Works with a local llama-server / LM Studio / Ollama endpoint, DeepSeek official API,
  or is fully disabled (Provider = mpOff: rule-based only). }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes, Math, StrUtils, fpjson, jsonparser,
  ZSearch.Types, ZSearch.Http, ZSearch.Text;

const
  REWRITE_SYSTEM_PROMPT =
    '你是搜索查询改写助手。把用户的原始需求改写成若干条互补的检索式，用于多引擎、多路召回。' +
    '要求：1. 保留真实意图；使用同义替换、委婉/中性表述、中英文互译、关键词拆分等多种表达；' +
    '2. 每条检索式不超过 40 个字，不要编号，不要解释；' +
    '3. 只输出一个 JSON 字符串数组，例如 ["python 教程 pdf", "python tutorial documentation"]。';

  ANSWER_SYSTEM_PROMPT =
    '你是 ZSearch Studio 的 AI 搜索助手。请只根据下面编号的资料回答问题：' +
    '- 用中文简洁作答，必要时分点；' +
    '- 每个关键结论后用 [编号] 标注来源；' +
    '- 如果资料不足，明确说明缺少什么，不要编造。';

  CLASSIFY_SYSTEM_PROMPT =
    '你是搜索结果相关性判定器。用户给出了他的需求与内容类型（信息/文档/文件/电影/视频/软件等）。' +
    '请判断这条搜索结果是否值得保留给用户。只输出一个 JSON 对象，不要解释，例如：{"keep": true, "reason": "切合主题"}。';

function ChatEnabled(const Cfg: TSearchConfig): Boolean;
function ChatUrl(const Cfg: TSearchConfig): string;
function ChatCompletion(const Cfg: TSearchConfig; const Messages: TJSONArray;
  MaxTokens: Integer; Temperature: Double; out Err: string): string;
function TestProvider(const Cfg: TSearchConfig; out Detail: string): Boolean;
function RewriteQuery(const Cfg: TSearchConfig; const Query: string; MaxVariants: Integer;
  out Variants: TStringArray; out Err: string): Boolean;
function AnswerQuestion(const Cfg: TSearchConfig; const Query, Context, Intent: string;
  out Answer, Err: string): Boolean;
function ClassifyItem(const Cfg: TSearchConfig; const Query, Intent, Title, Snippet: string;
  out Keep: Boolean; out Reason, Err: string): Boolean;

implementation

function ChatEnabled(const Cfg: TSearchConfig): Boolean;
begin
  if Cfg.Provider = mpOff then Exit(False);
  if Cfg.Provider = mpLocal then Exit(Trim(Cfg.LocalBaseUrl) <> '');
  Result := Trim(Cfg.DeepSeekBaseUrl) <> '';
end;

function ChatUrl(const Cfg: TSearchConfig): string;
var
  Base: string;
begin
  if Cfg.Provider = mpDeepSeek then Base := Trim(Cfg.DeepSeekBaseUrl) else Base := Trim(Cfg.LocalBaseUrl);
  while (Length(Base) > 0) and (Base[Length(Base)] = '/') do Delete(Base, Length(Base), 1);
  if Pos('/chat/completions', Base) > 0 then Result := Base
  else Result := Base + '/chat/completions';
end;

function ChatModel(const Cfg: TSearchConfig): string;
begin
  if Cfg.Provider = mpDeepSeek then Result := Trim(Cfg.DeepSeekModel) else Result := Trim(Cfg.LocalModel);
end;

function ChatApiKey(const Cfg: TSearchConfig): string;
begin
  if Cfg.Provider = mpDeepSeek then Result := Trim(Cfg.DeepSeekApiKey) else Result := '';
end;

function MakeMsg(const Role, Content: string): TJSONObject;
begin
  Result := TJSONObject.Create;
  Result.Add('role', TJSONString.Create(Role));
  Result.Add('content', TJSONString.Create(Content));
end;

function ChatCompletion(const Cfg: TSearchConfig; const Messages: TJSONArray;
  MaxTokens: Integer; Temperature: Double; out Err: string): string;
var
  BodyObj: TJSONObject;
  Resp: THttpResponse;
  D: TJSONData;
  Root, Msg, Choice: TJSONObject;
  Choices: TJSONArray;
  MsgD: TJSONData;
  Content: string;
  TimeoutMs: Integer;
begin
  Result := '';
  Err := '';
  if not ChatEnabled(Cfg) then begin Err := '未配置计算源'; Exit; end;
  BodyObj := TJSONObject.Create;
  try
    BodyObj.Add('model', TJSONString.Create(ChatModel(Cfg)));
    BodyObj.Add('messages', Messages.Clone);
    BodyObj.Add('max_tokens', MaxTokens);
    BodyObj.Add('temperature', Temperature);
    BodyObj.Add('stream', False);
    TimeoutMs := Max(Cfg.TimeoutSec, 60) * 1000;
    if Cfg.Provider = mpLocal then TimeoutMs := Max(Cfg.TimeoutSec * 2, 120) * 1000;
    Resp := HttpPostJson(ChatUrl(Cfg), BodyObj.AsJSON, ChatApiKey(Cfg), TimeoutMs);
    if not Resp.OK then begin Err := '计算源不可用：' + Resp.Err; Exit; end;
    if Resp.Status <> 200 then
    begin
      Content := DecodeBodyText(Resp.Body, Resp.ContentType);
      Err := '计算源返回 HTTP ' + IntToStr(Resp.Status) + '：' + Copy(Content, 1, 160);
      Exit;
    end;
    try
      D := GetJSON(string(DecodeBodyText(Resp.Body, Resp.ContentType)));
    except
      on E: Exception do
      begin
        Err := '计算源响应解析失败：' + E.Message;
        Exit;
      end;
    end;
    if D = nil then begin Err := '计算源响应为空'; Exit; end;
    try
      if not (D is TJSONObject) then begin Err := '计算源响应不是 JSON 对象'; Exit; end;
      Root := TJSONObject(D);
      if Root.Find('error') <> nil then
      begin
        Err := '计算源报错：' + Copy(Root.Find('error').AsJSON, 1, 160);
        Exit;
      end;
      if not (Root.Find('choices') is TJSONArray) then begin Err := '计算源响应缺少 choices'; Exit; end;
      Choices := TJSONArray(Root.Find('choices'));
      if Choices.Count = 0 then begin Err := '计算源返回空 choices'; Exit; end;
      if not (Choices.Items[0] is TJSONObject) then Exit;
      Choice := TJSONObject(Choices.Items[0]);
      MsgD := Choice.Find('message');
      if not (MsgD is TJSONObject) then Exit;
      Msg := TJSONObject(MsgD);
      if Msg.Find('content') <> nil then Content := Msg.Find('content').AsString else Content := '';
      Result := Trim(Content);
    finally
      D.Free;
    end;
  finally
    BodyObj.Free;
  end;
end;

function TestProvider(const Cfg: TSearchConfig; out Detail: string): Boolean;
var
  Msgs: TJSONArray;
  Err, Content: string;
begin
  Result := False;
  Detail := '';
  if not ChatEnabled(Cfg) then
  begin
    Detail := '计算源已关闭（仅用规则引擎）';
    Exit(False);
  end;
  if (Cfg.Provider = mpDeepSeek) and (Trim(Cfg.DeepSeekApiKey) = '') then
  begin
    Detail := '缺少 DeepSeek API Key';
    Exit(False);
  end;
  Msgs := TJSONArray.Create;
  try
    Msgs.Add(MakeMsg('user', '只回复两个字：可用'));
    Content := ChatCompletion(Cfg, Msgs, 16, 0.0, Err);
    if Err <> '' then
    begin
      Detail := Err;
      Exit(False);
    end;
    Result := True;
    Detail := '连接成功，模型回复：' + Copy(Content, 1, 60);
  finally
    Msgs.Free;
  end;
end;

function StripFences(const S: string): string;
var
  T: string;
  P: Integer;
begin
  T := Trim(S);
  if Copy(T, 1, 3) = '```' then
  begin
    P := Pos(#10, T);
    if P > 0 then T := Copy(T, P + 1, MaxInt);
    P := RPos('```', T);
    if P > 0 then T := Copy(T, 1, P - 1);
  end;
  Result := Trim(T);
end;

function RewriteQuery(const Cfg: TSearchConfig; const Query: string; MaxVariants: Integer;
  out Variants: TStringArray; out Err: string): Boolean;
var
  Msgs: TJSONArray;
  Reply, Clean: string;
  D: TJSONData;
  Arr: TJSONArray;
  I: Integer;
  V: string;
begin
  Result := False;
  Variants := nil;
  Err := '';
  if not ChatEnabled(Cfg) then Exit;
  Msgs := TJSONArray.Create;
  try
    Msgs.Add(MakeMsg('system', REWRITE_SYSTEM_PROMPT));
    Msgs.Add(MakeMsg('user', Query));
    Reply := ChatCompletion(Cfg, Msgs, 400, 0.4, Err);
  finally
    Msgs.Free;
  end;
  if Err <> '' then Exit;
  Clean := StripFences(Reply);
  try
    D := GetJSON(Clean);
  except
    Err := '改写结果不是合法 JSON';
    Exit;
  end;
  if D = nil then Exit;
  try
    if not (D is TJSONArray) then
    begin
      Err := '改写结果不是 JSON 数组';
      Exit;
    end;
    Arr := TJSONArray(D);
    for I := 0 to Arr.Count - 1 do
    begin
      if Arr.Items[I].JSONType <> jtString then Continue;
      V := Trim(Arr.Items[I].AsString);
      if (V = '') or (V = Query) then Continue;
      if Length(Variants) >= Max(0, MaxVariants) then Break;
      SetLength(Variants, Length(Variants) + 1);
      Variants[High(Variants)] := V;
    end;
    Result := Length(Variants) > 0;
  finally
    D.Free;
  end;
end;

function AnswerQuestion(const Cfg: TSearchConfig; const Query, Context, Intent: string;
  out Answer, Err: string): Boolean;
var
  Msgs: TJSONArray;
  UserMsg: string;
begin
  Result := False;
  Answer := '';
  Err := '';
  if not ChatEnabled(Cfg) then begin Err := '计算源已关闭'; Exit; end;
  UserMsg := '用户需求：' + Query + #10;
  if Intent <> '' then UserMsg := UserMsg + '期望结果类型：' + Intent + #10;
  UserMsg := UserMsg + #10 + '资料：' + #10 + Context;
  Msgs := TJSONArray.Create;
  try
    Msgs.Add(MakeMsg('system', ANSWER_SYSTEM_PROMPT));
    Msgs.Add(MakeMsg('user', UserMsg));
    Answer := ChatCompletion(Cfg, Msgs, 1200, 0.2, Err);
    Result := (Err = '') and (Answer <> '');
    if not Result and (Err = '') then Err := '计算源返回空答案';
  finally
    Msgs.Free;
  end;
end;

function ClassifyItem(const Cfg: TSearchConfig; const Query, Intent, Title, Snippet: string;
  out Keep: Boolean; out Reason, Err: string): Boolean;
var
  Msgs: TJSONArray;
  Reply, Clean: string;
  D: TJSONData;
  Obj: TJSONObject;
  V: TJSONData;
begin
  Result := False;
  Keep := False;
  Reason := '';
  Err := '';
  if not ChatEnabled(Cfg) then Exit;
  Msgs := TJSONArray.Create;
  try
    Msgs.Add(MakeMsg('system', CLASSIFY_SYSTEM_PROMPT));
    Msgs.Add(MakeMsg('user', '需求：' + Query + #10 + '想要的结果类型：' + Intent + #10 +
      '结果标题：' + Title + #10 + '结果摘要：' + Copy(Snippet, 1, 240)));
    Reply := ChatCompletion(Cfg, Msgs, 120, 0.0, Err);
  finally
    Msgs.Free;
  end;
  if Err <> '' then Exit;
  Clean := StripFences(Reply);
  if Pos('{', Clean) > 0 then Clean := Copy(Clean, Pos('{', Clean), MaxInt);
  if RPos('}', Clean) > 0 then Clean := Copy(Clean, 1, RPos('}', Clean));
  try
    D := GetJSON(Clean);
  except
    Err := '判定结果不是合法 JSON';
    Exit;
  end;
  if D = nil then Exit;
  try
    if D is TJSONObject then
    begin
      Obj := TJSONObject(D);
      V := Obj.Find('keep');
      if V <> nil then
      begin
        if V.JSONType = jtBoolean then Keep := V.AsBoolean
        else if V.JSONType = jtString then Keep := LowerCase(V.AsString) = 'true';
        Result := True;
      end;
      if Obj.Find('reason') <> nil then Reason := Copy(Obj.Find('reason').AsString, 1, 80);
    end
    else Result := False;
  finally
    D.Free;
  end;
end;

end.