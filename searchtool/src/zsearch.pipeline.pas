unit ZSearch.Pipeline;

{ Closed-loop AI search pipeline running in a background thread:
  rewrite queries -> multi-engine recall (11 self-developed plugins) -> URL/magnet dedup + RRF ->
  crawl top pages & extract passages (chunk + BM25) -> feedback filter (rules + optional AI
  re-judge + user feedback learning) -> cited AI answer or rule summary. }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes, SyncObjs, Math, StrUtils, LazUTF8, RegExpr,
  ZSearch.Types, ZSearch.Http, ZSearch.Text, ZSearch.Engines, ZSearch.Llm, ZSearch.Filter;

type
  TCrawlCand = record
    Url: string;
    Anchor: string;
    Hits: Integer;
  end;

type
  TSearchStatus = record
    Running: Boolean;
    Done: Boolean;
    Error: string;
    Phase: string;
    Percent: Integer;
    Log: TStringArray;
    Variants: TStringArray;
    Items: TSearchItemArray;
    RawItems: TSearchItemArray;
    EngineStats: TStringArray;
    Answer: string;
    AnswerErr: string;
    AnswerByAi: Boolean;
    TotalRaw: Integer;
    KeptCount: Integer;
    IntentIdx: Integer;
    ElapsedMs: Int64;
  end;

  TSearchPipeline = class(TThread)
  private
    FCfg: TSearchConfig;
    FQuery: string;
    FIntentSel: Integer;
    FSite: string;
    FState: TSearchStatus;
    FLock: TCriticalSection;
    FCrawled: TStringList;
    procedure SetPhase(const P: string; Pct: Integer);
    procedure AddLog(const S: string);
    procedure CommitItems(const Items: TSearchItemArray; Raw, Kept: Integer);
    procedure CommitRaw(const Items: TSearchItemArray);
    procedure SetAnswer(const A, Err: string; ByAi: Boolean);
    function DoSearch: Boolean;
    procedure CrawlSite(const Domain, Query: string; var Items: TSearchItemArray;
      var Seen: TStringList);
    procedure EnrichItem(var It: TSearchItem);
  protected
    procedure Execute; override;
  public
    constructor Create(const Cfg: TSearchConfig; const Query: string; IntentSel: Integer;
      const Site: string = '');
    destructor Destroy; override;
    procedure RequestCancel;
    function Snapshot: TSearchStatus;
  end;

function EngineLabel(const Name: string): string;
function RunSearchSync(const Cfg: TSearchConfig; const Query: string; IntentSel: Integer;
  const Site: string; out State: TSearchStatus; const TimeoutMs: Integer = 240000): Boolean;
function BuildAnswerContext(const Items: TSearchItemArray; MaxItems, MaxChars: Integer;
  out Used: Integer): string;
function BuildRuleAnswer(const Query: string; IntentIdx: Integer;
  const Items: TSearchItemArray; out Kept: Integer): string;

implementation

function EngineLabel(const Name: string): string;
begin
  if Name = 'bing' then Result := '必应'
  else if Name = 'so360' then Result := '360搜索'
  else if Name = 'quark' then Result := '夸克'
  else if Name = 'baidu' then Result := '百度'
  else if Name = 'duckduckgo' then Result := 'DuckDuckGo'
  else if Name = 'github' then Result := 'GitHub'
  else if Name = 'arxiv' then Result := 'arXiv'
  else if Name = 'hackernews' then Result := 'Hacker News'
  else if Name = 'stackoverflow' then Result := 'Stack Overflow'
  else if Name = 'limetorrents' then Result := 'LimeTorrents'
  else if Name = 'magnet_meta' then Result := '磁力镜像'
  else if Name = 'site' then Result := '指定站点'
  else Result := Name;
end;

constructor TSearchPipeline.Create(const Cfg: TSearchConfig; const Query: string; IntentSel: Integer;
  const Site: string);
begin
  inherited Create(True);
  FreeOnTerminate := False;
  FCfg := Cfg;
  FQuery := Trim(Query);
  FIntentSel := IntentSel;
  FSite := Trim(Site);
  FLock := TCriticalSection.Create;
  FCrawled := TStringList.Create;
  FCrawled.Sorted := True;
  FCrawled.Duplicates := dupIgnore;
  FState := Default(TSearchStatus);
  FState.Running := True;
end;

destructor TSearchPipeline.Destroy;
begin
  FCrawled.Free;
  FLock.Free;
  inherited Destroy;
end;

procedure TSearchPipeline.RequestCancel;
begin
  Terminate;
end;

procedure TSearchPipeline.SetPhase(const P: string; Pct: Integer);
begin
  FLock.Enter;
  try
    FState.Phase := P;
    FState.Percent := EnsureRange(Pct, 0, 100);
  finally
    FLock.Leave;
  end;
end;

procedure TSearchPipeline.AddLog(const S: string);
begin
  FLock.Enter;
  try
    SetLength(FState.Log, Length(FState.Log) + 1);
    FState.Log[High(FState.Log)] := S;
  finally
    FLock.Leave;
  end;
end;

procedure TSearchPipeline.CommitItems(const Items: TSearchItemArray; Raw, Kept: Integer);
begin
  FLock.Enter;
  try
    FState.Items := Copy(Items);
    FState.TotalRaw := Raw;
    FState.KeptCount := Kept;
  finally
    FLock.Leave;
  end;
end;

procedure TSearchPipeline.CommitRaw(const Items: TSearchItemArray);
begin
  FLock.Enter;
  try
    FState.RawItems := Copy(Items);
  finally
    FLock.Leave;
  end;
end;

procedure TSearchPipeline.SetAnswer(const A, Err: string; ByAi: Boolean);
begin
  FLock.Enter;
  try
    FState.Answer := A;
    FState.AnswerErr := Err;
    FState.AnswerByAi := ByAi;
  finally
    FLock.Leave;
  end;
end;

function TSearchPipeline.Snapshot: TSearchStatus;
begin
  FLock.Enter;
  try
    Result := FState;
    Result.RawItems := Copy(FState.RawItems);
    Result.Log := Copy(FState.Log);
    Result.EngineStats := Copy(FState.EngineStats);
    Result.Variants := Copy(FState.Variants);
    Result.Items := Copy(FState.Items);
  finally
    FLock.Leave;
  end;
end;

procedure TSearchPipeline.Execute;
begin
  FState.Running := True;
  try
    DoSearch;
  except
    on E: Exception do
    begin
      AddLog('出错：' + E.ClassName + ': ' + E.Message);
      FLock.Enter;
      try
        FState.Error := E.Message;
        FState.Phase := '出错';
      finally
        FLock.Leave;
      end;
    end;
  end;
  FLock.Enter;
  try
    FState.Running := False;
    FState.Done := True;
    if FState.Error = '' then
    begin
      FState.Phase := '完成';
      FState.Percent := 100;
    end;
  finally
    FLock.Leave;
  end;
end;

function ItemKey(const It: TSearchItem): string;
begin
  if (It.Kind = 'magnet') or (Copy(It.Url, 1, 7) = 'magnet:') then
  begin
    if It.InfoHash <> '' then Result := 'magnet:' + It.InfoHash
    else Result := 'magnet:' + It.Url;
  end
  else
    Result := NormalizeUrl(It.Url);
end;

function TSearchPipeline.DoSearch: Boolean;
var
  T0: QWord;
  Items, Sorted_: TSearchItemArray;
  Seen: TStringList;
  IntentIdx, I, J, K, Limit, RawCount, Kept, VariantIdx, RankIdx: Integer;
  Queries, Rewrites: TStringArray;
  Q, Dom: string;
  Res: TSearchItemArray;
  Err, StatLine, Verdict, Reason, Ctx, Ans, AnsErr: string;
  T1: QWord;
  AiChecked, AiKeepCap: Integer;
  Keep: Boolean;
  TmpIt: TSearchItem;
  order: TList;
  Arr: TSearchItemArray;
  procedure AddUnique(const Src: TSearchItemArray; RrfWeight: Double);
  var
    X: Integer;
    It: TSearchItem;
    Key: string;
    Idx: Integer;
    P: PtrInt;
  begin
    for X := 0 to High(Src) do
    begin
      if Terminated then Exit;
      It := Src[X];
      Key := ItemKey(It);
      if Key = '' then Continue;
      P := Seen.IndexOf(Key);
      if P >= 0 then
      begin
        Idx := PtrInt(Seen.Objects[P]);
        Items[Idx].RrfScore := Items[Idx].RrfScore + RrfWeight / (60.0 + It.Rank);
        { keep richer snippet }
        if Length(It.Snippet) > Length(Items[Idx].Snippet) then
          Items[Idx].Snippet := It.Snippet;
        if (Items[Idx].Magnet = '') and (It.Magnet <> '') then
        begin
          Items[Idx].Magnet := It.Magnet;
          Items[Idx].InfoHash := It.InfoHash;
        end;
      end
      else
      begin
        It.RrfScore := RrfWeight / (60.0 + It.Rank);
        SetLength(Items, Length(Items) + 1);
        Items[High(Items)] := It;
        Seen.AddObject(Key, TObject(PtrInt(High(Items))));
      end;
    end;
  end;

begin
  Result := False;
  T0 := GetTickCount64;
  Items := nil;
  Seen := TStringList.Create;
  Seen.Sorted := False;
  { Use a sorted, case-insensitive list of keys with object index; dup keys handled by IndexOf }
  try
    if FQuery = '' then
    begin
      FState.Error := '搜索词为空';
      Exit;
    end;
    IntentIdx := EffectiveIntent(FIntentSel, FQuery);
    FState.IntentIdx := IntentIdx;
    AddLog('开始搜索：' + FQuery);
    AddLog('期望类型：' + IntentLabels[IntentIdx] + '（' + IntentKeys[IntentIdx] + '）；计算源：' + ProviderName(FCfg.Provider));
    SetPhase('正在改写检索式…', 5);

    { 1. Query rewriting }
    Queries := nil;
    SetLength(Queries, 1);
    Queries[0] := FQuery;
    if ChatEnabled(FCfg) and (FCfg.MaxVariants > 0) then
    begin
      try
        if RewriteQuery(FCfg, FQuery, FCfg.MaxVariants, Rewrites, Err) then
        begin
          for I := 0 to High(Rewrites) do
          begin
            SetLength(Queries, Length(Queries) + 1);
            Queries[High(Queries)] := Rewrites[I];
          end;
          AddLog('AI 改写得到 ' + IntToStr(Length(Rewrites)) + ' 条互补检索式：');
          for I := 1 to High(Queries) do
            AddLog('  · ' + Queries[I]);
        end
        else
          AddLog('AI 改写未生效（' + Err + '），使用原始检索式');
      except
        on E: Exception do AddLog('AI 改写异常：' + E.Message + '，使用原始检索式');
      end;
    end;
    FLock.Enter;
    try
      FState.Variants := Copy(Queries);
    finally
      FLock.Leave;
    end;
    if Terminated then Exit;

    { 2. Deep site crawl: site:domain recall + homepage / sitemap scouting }
    if FSite <> '' then
    begin
      Dom := FSite;
      if Pos('://', Dom) > 0 then
        Dom := Copy(Dom, Pos('://', Dom) + 3, MaxInt);
      if Pos('/', Dom) > 0 then Dom := Copy(Dom, 1, Pos('/', Dom) - 1);
      Dom := LowerCase(Dom);
      if Copy(Dom, 1, 4) = 'www.' then Delete(Dom, 1, 4);
      if Dom <> '' then
      begin
        for I := 0 to High(Queries) do
          Queries[I] := Queries[I] + ' site:' + Dom;
        SetPhase('正在定向侦察站点 ' + Dom + ' …', 12);
        AddLog('指定站点模式：site:' + Dom + '，抓取首页与 sitemap 匹配页面');
        try
          CrawlSite(Dom, FQuery, Items, Seen);
        except
          on E: Exception do AddLog('站点侦察异常：' + E.Message);
        end;
        AddLog('站点侦察新增 ' + IntToStr(Length(Items)) + ' 条候选');
      end;
    end;

    { 3. Multi-engine recall across variants (dedup + RRF) }
    SetPhase('正在多引擎召回…', 16);
    Limit := Max(1, FCfg.MaxPerEngine);
    for VariantIdx := 0 to High(Queries) do
    begin
      if Terminated then Exit;
      Q := Queries[VariantIdx];
      if VariantIdx > 0 then AddLog('召回变体 ' + IntToStr(VariantIdx) + '：' + Q);
      for I := 0 to High(FCfg.Engines) do
      begin
        if Terminated then Exit;
        if not EngineKnown(FCfg.Engines[I]) then Continue;
        T1 := GetTickCount64;
        Err := '';
        Res := nil;
        try
          RunEngine(FCfg.Engines[I], Q, FCfg, Limit, Res, Err);
        except
          on E: Exception do Err := E.Message;
        end;
        StatLine := EngineLabel(FCfg.Engines[I]) + '：' + IntToStr(Length(Res)) + ' 条';
        if Err <> '' then StatLine := StatLine + '（' + Copy(Err, 1, 70) + '）';
        StatLine := StatLine + ' · ' + IntToStr(GetTickCount64 - T1) + 'ms';
        if VariantIdx = 0 then
        begin
          FLock.Enter;
          try
            SetLength(FState.EngineStats, Length(FState.EngineStats) + 1);
            FState.EngineStats[High(FState.EngineStats)] := StatLine;
          finally
            FLock.Leave;
          end;
        end;
        AddLog('  [' + EngineLabel(FCfg.Engines[I]) + '] ' + StatLine);
        AddUnique(Res, IfThen(VariantIdx = 0, 1.0, 0.88));
      end;
    end;
    RawCount := Length(Items);
    if RawCount = 0 then
    begin
      AddLog('所有引擎均未返回结果');
      FState.Error := '所有引擎均未返回结果，请检查网络或引擎开关';
      CommitItems(Items, 0, 0);
      CommitRaw(Items);
      Exit;
    end;
    AddLog('原始召回 ' + IntToStr(RawCount) + ' 条（已按 URL / infohash 去重）');
    CommitItems(Items, RawCount, 0);

    { 4. Crawl enrichment: pick top FetchTopN candidate pages by pre-score }
    if (FCfg.FetchTopN > 0) and (not Terminated) then
    begin
      SetPhase('正在抓取正文与 BM25 摘录…', 55);
      order := TList.Create;
      try
        for I := 0 to RawCount - 1 do
        begin
          Items[I].Score := ScoreItem(FQuery, IntentIdx, FCfg, Items[I], Reason);
          order.Add(TObject(PtrInt(I)));
        end;
        { insertion-ish sort: simplest selection of top FetchTopN repeatedly }
        I := 0;
        while (I < FCfg.FetchTopN) and (not Terminated) do
        begin
          K := -1;
          for J := 0 to order.Count - 1 do
          begin
            RankIdx := PtrInt(order[J]);
            if RankIdx < 0 then Continue;
            if (Items[RankIdx].Kind = 'magnet') or (Copy(Items[RankIdx].Url, 1, 4) <> 'http') then Continue;
            if (K < 0) or (Items[RankIdx].Score > Items[K].Score) then K := RankIdx;
          end;
          if K < 0 then Break;
          order[order.IndexOf(TObject(PtrInt(K)))] := TObject(PtrInt(-1));
          if Items[K].CrawlNote = '' then
          begin
            try
              EnrichItem(Items[K]);
            except
              on E: Exception do Items[K].CrawlNote := '抓取异常：' + E.Message;
            end;
            if Items[K].CrawlNote <> '' then
              AddLog('  抓取 ' + HostOf(Items[K].Url) + ' → ' + Items[K].CrawlNote);
          end;
          Inc(I);
        end;
      finally
        order.Free;
      end;
      CommitItems(Items, RawCount, 0);
    end;
    if Terminated then Exit;

    { 5. Feedback filter: rules + optional AI re-judgment }
    CommitRaw(Items);
    SetPhase('正在二次过滤（规则 + 反馈 + AI 判定）…', 74);
    ApplyRules(FQuery, IntentIdx, FCfg, Items);
    Kept := CountMatched(Items);
    AddLog('规则过滤：保留 ' + IntToStr(Kept) + ' / ' + IntToStr(RawCount));

    if FCfg.Filter.UseAiFilter and ChatEnabled(FCfg) and (Kept > 0) and (not Terminated) then
    begin
      AiChecked := 0;
      AiKeepCap := 8;
      { Judge only thin-context items first? Simply iterate matched items by score desc. }
      order := TList.Create;
      try
        for I := 0 to High(Items) do
          if Items[I].Matched then order.Add(TObject(PtrInt(I)));
        { sort by score desc (simple selection) }
        for I := 0 to order.Count - 2 do
          for J := I + 1 to order.Count - 1 do
            if Items[PtrInt(order[J])].Score > Items[PtrInt(order[I])].Score then
              order.Exchange(I, J);
        for I := 0 to order.Count - 1 do
        begin
          if Terminated then Exit;
          if AiChecked >= AiKeepCap then Break;
          J := PtrInt(order[I]);
          Err := '';
          try
            if not ClassifyItem(FCfg, FQuery, IntentLabels[IntentIdx], Items[J].Title,
              Items[J].Snippet + ' ' + Items[J].Excerpt, Keep, Reason, Err) then
            begin
              AddLog('AI 判定中止：' + Err);
              Break;
            end;
          except
            on E: Exception do
            begin
              AddLog('AI 判定异常：' + E.Message);
              Break;
            end;
          end;
          Inc(AiChecked);
          if Keep then
            Items[J].CatReason := Items[J].CatReason + 'AI：保留（' + Reason + '）'
          else
          begin
            Items[J].Matched := False;
            Items[J].BlockReason := 'AI 判定不相关：' + Reason;
          end;
          SetPhase(Format('AI 二次判定 %d / %d …', [AiChecked, Min(AiKeepCap, order.Count)]), 80 + AiChecked * 2);
        end;
      finally
        order.Free;
      end;
      AddLog('AI 二次判定完成：共复核 ' + IntToStr(AiChecked) + ' 条，保留 ' + IntToStr(CountMatched(Items)));
      Kept := CountMatched(Items);
    end
    else if FCfg.Filter.UseAiFilter and not ChatEnabled(FCfg) then
      AddLog('计算源未启用，跳过 AI 二次判定（仅用规则 + 反馈）');

    { Sort: matched first by score desc, then blocked by score desc }
    Arr := nil;
    for K := 0 to 1 do
    begin
      Sorted_ := nil;
      for I := 0 to High(Items) do
      begin
        if (K = 0) <> Items[I].Matched then Continue;
        SetLength(Sorted_, Length(Sorted_) + 1);
        Sorted_[High(Sorted_)] := Items[I];
      end;
      for I := 0 to High(Sorted_) - 1 do
        for J := I + 1 to High(Sorted_) do
          if Sorted_[J].Score > Sorted_[I].Score then
          begin
            TmpIt := Sorted_[I];
            Sorted_[I] := Sorted_[J];
            Sorted_[J] := TmpIt;
          end;
      for I := 0 to High(Sorted_) do
      begin
        SetLength(Arr, Length(Arr) + 1);
        Arr[High(Arr)] := Sorted_[I];
      end;
    end;
    Items := Arr;
    CommitItems(Items, RawCount, Kept);
    if Terminated then Exit;

    { 6. Answer: AI with citations, or local rule summary }
    SetPhase('正在生成带引用的答案…', 92);
    if (FCfg.Provider <> mpOff) and (Kept > 0) then
    begin
      Ctx := BuildAnswerContext(Items, 6, 5600, K);
      AnsErr := '';
      try
        if AnswerQuestion(FCfg, FQuery, Ctx, IntentLabels[IntentIdx], Ans, AnsErr) then
        begin
          SetAnswer(Ans, '', True);
          AddLog('AI 答案已生成（引用 ' + IntToStr(K) + ' 条资料）');
        end
        else
        begin
          SetAnswer(BuildRuleAnswer(FQuery, IntentIdx, Items, K), AnsErr, False);
          AddLog('AI 答案失败：' + AnsErr + '，已降级为规则摘要');
        end;
      except
        on E: Exception do
        begin
          AnsErr := E.Message;
          SetAnswer(BuildRuleAnswer(FQuery, IntentIdx, Items, K), AnsErr, False);
          AddLog('AI 答案异常：' + E.Message + '，已降级为规则摘要');
        end;
      end;
    end
    else
    begin
      SetAnswer(BuildRuleAnswer(FQuery, IntentIdx, Items, K), '', False);
      if Kept = 0 then AddLog('没有通过过滤器的高相关结果，可放宽最低分或清空排除词后重新过滤');
    end;

    FLock.Enter;
    try
      FState.ElapsedMs := GetTickCount64 - T0;
    finally
      FLock.Leave;
    end;
    AddLog(Format('完成：耗时 %.1f 秒，原始 %d 条，保留 %d 条', [(GetTickCount64 - T0) / 1000.0, RawCount, Kept]));
    Result := True;
  finally
    Seen.Free;
  end;
end;

procedure TSearchPipeline.EnrichItem(var It: TSearchItem);
var
  Resp: THttpResponse;
  Html, Title, Desc, Text, Ex: string;
  Chunks: TStringArray;
  Scores: TDoubleArray;
  I, Best: Integer;
  T: QWord;
begin
  if FCrawled.IndexOf(NormalizeUrl(It.Url)) >= 0 then
  begin
    It.CrawlNote := It.CrawlNote;
    Exit;
  end;
  FCrawled.Add(NormalizeUrl(It.Url));
  T := GetTickCount64;
  Resp := HttpGet(It.Url, ['Accept-Language: zh-CN,zh;q=0.9,en;q=0.8'], FCfg.FetchTimeoutSec * 1000, 900000);
  if not Resp.OK then
  begin
    It.CrawlNote := '抓取失败：' + Copy(Resp.Err, 1, 60);
    Exit;
  end;
  if Resp.Status <> 200 then
  begin
    It.CrawlNote := 'HTTP ' + IntToStr(Resp.Status);
    Exit;
  end;
  Html := DecodeBodyText(Resp.Body, Resp.ContentType);
  if not ExtractPage(Html, Title, Desc, Text) then
  begin
    It.CrawlNote := '正文过短（' + IntToStr(UTF8Length(Text)) + ' 字）';
    if Length(Text) > 0 then It.Excerpt := Copy(Text, 1, 400);
    Exit;
  end;
  It.PageTitle := Title;
  Chunks := ChunkText(Text, 700, 80);
  Scores := BM25Scores(FQuery, Chunks);
  if Length(Scores) > 0 then
  begin
    Best := 0;
    for I := 1 to High(Scores) do
      if Scores[I] > Scores[Best] then Best := I;
    Ex := Chunks[Best];
    { include the next chunk if short }
    if (Length(Ex) < 380) and (Best + 1 <= High(Chunks)) then
      Ex := Ex + ' ' + Chunks[Best + 1];
    It.Excerpt := Copy(Ex, 1, 900);
  end
  else
    It.Excerpt := Copy(Text, 1, 600);
  It.CrawlNote := Format('正文 %d 字，%d 段，BM25 摘录 %dms', [UTF8Length(Text), Length(Chunks), GetTickCount64 - T]);
end;

procedure TSearchPipeline.CrawlSite(const Domain, Query: string; var Items: TSearchItemArray;
  var Seen: TStringList);
var
  Resp: THttpResponse;
  Home, SitemapUrl, Html: string;
  Links: TStringArray;
  I, J, Added, MaxPages: Integer;
  Terms: TStringArray;
  L, Path, Title, Desc, Text, Ex, Key: string;
  Hits, BestLink: Integer;
  Candidates: array of TCrawlCand;
  R: TRegExpr;
  Loc: string;
  EndPos: Integer;
  It: TSearchItem;
  Chunks: TStringArray;
  Scores: TDoubleArray;
  Best: Integer;

  procedure AddCandidate(const U, A: string);
  var
    X: Integer;
  begin
    if Length(Candidates) >= 120 then Exit;
    if HostOf(U) = '' then Exit;
    for X := 0 to High(Candidates) do
      if Candidates[X].Url = U then Exit;
    SetLength(Candidates, Length(Candidates) + 1);
    Candidates[High(Candidates)].Url := U;
    Candidates[High(Candidates)].Anchor := A;
    Candidates[High(Candidates)].Hits := 0;
  end;

  function ScoreLink(const U, A: string): Integer;
  var
    X: Integer;
    H: string;
  begin
    Result := 0;
    H := LowerCase(UrlDecode(U) + ' ' + A);
    for X := 0 to High(Terms) do
      if PosTextCI(Terms[X], H) > 0 then Inc(Result);
    if PosTextCI('torrent', H) > 0 then Inc(Result);
    if PosTextCI('download', H) > 0 then Inc(Result);
  end;

begin
  Terms := QueryTerms(Query);
  Candidates := nil;
  Home := 'https://' + Domain + '/';
  Resp := HttpGet(Home, ['Accept-Language: zh-CN,zh;q=0.9'], FCfg.TimeoutSec * 1000, 700000);
  if Resp.OK and (Resp.Status = 200) then
  begin
    Html := DecodeBodyText(Resp.Body, Resp.ContentType);
    Links := ExtractLinks(Html, Home);
    for I := 0 to High(Links) do
    begin
      L := Links[I];
      J := Pos('#', L);
      if J > 0 then L := Copy(L, 1, J - 1);
      if Copy(L, 1, 4) <> 'http' then Continue;
      if Pos(Domain, LowerCase(L)) = 0 then Continue;
      if (Pos('.css', LowerCase(L)) > 0) or (Pos('.js', LowerCase(L)) > 0) or
         (Pos('.png', LowerCase(L)) > 0) or (Pos('.jpg', LowerCase(L)) > 0) then Continue;
      if Pos('#', Links[I]) > 0 then
        AddCandidate(L, Copy(Links[I], Pos('#', Links[I]) + 1, MaxInt))
      else
        AddCandidate(L, '');
    end;
  end;
  { sitemap scouting }
  SitemapUrl := 'https://' + Domain + '/sitemap.xml';
  Resp := HttpGet(SitemapUrl, [], FCfg.TimeoutSec * 1000, 400000);
  if Resp.OK and (Resp.Status = 200) then
  begin
    Html := DecodeBodyText(Resp.Body, Resp.ContentType);
    R := TRegExpr.Create('(?is)<loc>\s*(.*?)\s*</loc>');
    try
      try
        if R.Exec(Html) then
          repeat
            Loc := Trim(HtmlUnescape(R.Match[1]));
            if Copy(Loc, 1, 4) <> 'http' then Continue;
            if Pos(Domain, LowerCase(Loc)) = 0 then Continue;
            if Length(Candidates) >= 120 then Break;
            { only keep likely detail pages }
            if (Pos('.xml', LowerCase(Loc)) > 0) then Continue;
            AddCandidate(Loc, '');
          until not R.ExecNext;
      except
      end;
    finally
      R.Free;
    end;
  end;
  { rank candidates by query term hits in url/anchor, then fetch top pages }
  for I := 0 to High(Candidates) do
    Candidates[I].Hits := ScoreLink(Candidates[I].Url, Candidates[I].Anchor);
  for I := 0 to High(Candidates) - 1 do
    for J := I + 1 to High(Candidates) do
      if Candidates[J].Hits > Candidates[I].Hits then
      begin
        L := Candidates[I].Url; Candidates[I].Url := Candidates[J].Url; Candidates[J].Url := L;
        L := Candidates[I].Anchor; Candidates[I].Anchor := Candidates[J].Anchor; Candidates[J].Anchor := L;
        Hits := Candidates[I].Hits; Candidates[I].Hits := Candidates[J].Hits; Candidates[J].Hits := Hits;
      end;
  MaxPages := EnsureRange(FCfg.FetchTopN + 2, 3, 8);
  Added := 0;
  for I := 0 to High(Candidates) do
  begin
    if Terminated then Exit;
    if Added >= MaxPages then Break;
    if (I >= MaxPages) and (Candidates[I].Hits = 0) then Break;
    Key := NormalizeUrl(Candidates[I].Url);
    if Seen.IndexOf(Key) >= 0 then Continue;
    Resp := HttpGet(Candidates[I].Url, ['Accept-Language: zh-CN,zh;q=0.9'], FCfg.FetchTimeoutSec * 1000, 800000);
    if (not Resp.OK) or (Resp.Status <> 200) then Continue;
    Html := DecodeBodyText(Resp.Body, Resp.ContentType);
    if not ExtractPage(Html, Title, Desc, Text) then Continue;
    Chunks := ChunkText(Text, 700, 80);
    Scores := BM25Scores(Query, Chunks);
    Ex := '';
    if Length(Scores) > 0 then
    begin
      Best := 0;
      for J := 1 to High(Scores) do
        if Scores[J] > Scores[Best] then Best := J;
      Ex := Copy(Chunks[Best], 1, 700);
    end;
    if Ex = '' then Ex := Copy(Text, 1, 500);
    It := Default(TSearchItem);
    if Title = '' then Title := Candidates[I].Anchor;
    if Title = '' then Title := Candidates[I].Url;
    It.Title := Title;
    It.Url := Candidates[I].Url;
    It.Snippet := Ex;
    It.Engine := 'site';
    It.Kind := 'web';
    It.Rank := Added + 1;
    It.RrfScore := 0.5 + 0.03 * Min(Candidates[I].Hits, 5);
    It.Excerpt := Ex;
    It.PageTitle := Title;
    It.CrawlNote := Format('站点深搜已抓取（%d 字，链接匹配 %d 词）', [UTF8Length(Text), Candidates[I].Hits]);
    FCrawled.Add(Key);
    SetLength(Items, Length(Items) + 1);
    Items[High(Items)] := It;
    Seen.AddObject(Key, TObject(PtrInt(High(Items))));
    Inc(Added);
  end;
  if Added = 0 then
  begin
    { at least keep homepage as a candidate }
    if Length(Candidates) = 0 then
    begin
      It := Default(TSearchItem);
      It.Title := Domain + ' 首页';
      It.Url := Home;
      It.Snippet := '站点首页（未发现可匹配的内部链接）';
      It.Engine := 'site';
      It.Kind := 'web';
      It.Rank := 1;
      It.RrfScore := 0.3;
      SetLength(Items, Length(Items) + 1);
      Items[High(Items)] := It;
      Seen.AddObject(NormalizeUrl(Home), TObject(PtrInt(High(Items))));
    end;
  end;
  if EndPos = 0 then ;
end;

function BuildAnswerContext(const Items: TSearchItemArray; MaxItems, MaxChars: Integer;
  out Used: Integer): string;
var
  I, N: Integer;
  Blk, Body: string;
begin
  Result := '';
  Used := 0;
  N := 0;
  for I := 0 to High(Items) do
  begin
    if not Items[I].Matched then Continue;
    if N >= MaxItems then Break;
    Body := Items[I].Excerpt;
    if Body = '' then Body := Items[I].Snippet;
    if Body = '' then Body := Items[I].Title;
    Body := Copy(Body, 1, 1200);
    Inc(N);
    Blk := Format('[%d] %s'#10'URL: %s'#10'摘录：%s'#10#10, [N, Items[I].Title, Items[I].Url, Body]);
    if (MaxChars > 0) and (Length(Result) + Length(Blk) > MaxChars * 3) then Break;
    Result := Result + Blk;
  end;
  Used := N;
end;

function BuildRuleAnswer(const Query: string; IntentIdx: Integer;
  const Items: TSearchItemArray; out Kept: Integer): string;
var
  I, N: Integer;
  L: TStringList;
  Snip: string;
begin
  Kept := CountMatched(Items);
  L := TStringList.Create;
  try
    L.Add('【规则摘要 · 未使用 AI 计算源】');
    L.Add('需求：' + Query + '　|　期望类型：' + IntentLabels[IntentIdx] + '　|　保留高相关 ' + IntToStr(Kept) + ' 条');
    L.Add('');
    N := 0;
    for I := 0 to High(Items) do
    begin
      if not Items[I].Matched then Continue;
      Inc(N);
      if N > 8 then Break;
      Snip := Items[I].Excerpt;
      if Snip = '' then Snip := Items[I].Snippet;
      Snip := WsCollapse(Snip);
      if Length(Snip) > 160 then Snip := Copy(Snip, 1, 160) + '…';
      L.Add(Format('-%d. [%s] %s（得分 %.2f）', [N, EngineLabel(Items[I].Engine), Items[I].Title, Items[I].Score]));
      L.Add('     ' + Items[I].Url);
      if Snip <> '' then L.Add('     ' + Snip);
      L.Add('');
    end;
    if N = 0 then
      L.Add('没有通过反馈过滤器的结果。可在过滤条放宽最低分 / 清空排除词 / 关闭 AI 判定后点击“重新过滤”。');
    Result := Trim(L.Text);
  finally
    L.Free;
  end;
end;

function RunSearchSync(const Cfg: TSearchConfig; const Query: string; IntentSel: Integer;
  const Site: string; out State: TSearchStatus; const TimeoutMs: Integer): Boolean;
var
  P: TSearchPipeline;
  T0: QWord;
begin
  Result := False;
  P := TSearchPipeline.Create(Cfg, Query, IntentSel, Site);
  try
    P.Start;
    T0 := GetTickCount64;
    while (not P.Finished) and (GetTickCount64 - T0 < QWord(TimeoutMs)) do
      Sleep(50);
    if not P.Finished then
    begin
      P.RequestCancel;
      P.WaitFor;
      State := P.Snapshot;
      State.Error := '搜索超时（' + IntToStr(TimeoutMs div 1000) + ' 秒）';
      Exit(False);
    end;
    State := P.Snapshot;
    Result := State.Error = '';
  finally
    P.Free;
  end;
end;

end.