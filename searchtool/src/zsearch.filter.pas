unit ZSearch.Filter;

{ Feedback information filter: query intent classification, rule-based relevance
  scoring (term coverage, intent evidence, engine kind), hard include / exclude words,
  and user-feedback learning from zsearch.feedback.json. }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes, LazUTF8, ZSearch.Types, ZSearch.Text;

const
  INTENT_COUNT = 8;
  IntentKeys: array[0..INTENT_COUNT - 1] of string =
    ('auto', 'info', 'doc', 'file', 'movie', 'video', 'software', 'other');
  IntentLabels: array[0..INTENT_COUNT - 1] of string =
    ('自动识别', '信息 / 资料', '文档', '文件 / 资源', '电影', '视频', '软件', '其他');

function IntentIndex(const KeyOrLabel: string): Integer;
function DetectIntent(const Query: string): Integer;
function EffectiveIntent(const SelectedIndex: Integer; const Query: string): Integer;
function QueryTerms(const Query: string): TStringArray;
function ScoreItem(const Query: string; IntentIdx: Integer; const Cfg: TSearchConfig;
  const It: TSearchItem; out Reasons: string): Double;
procedure ApplyRules(const Query: string; IntentIdx: Integer; const Cfg: TSearchConfig;
  var Items: TSearchItemArray);
function CountMatched(const Items: TSearchItemArray): Integer;
function TopMatchedIndex(const Items: TSearchItemArray): Integer;

implementation

const
  STOP_WORDS = '我 我要 要 找 的 了 吗 呢 请 帮我 帮 想 需要 一个 一些 哪些 什么 怎么 如何 在哪 里 有 没 和 与 及 或 是 在 把 给 这 那 个 吧 啊 一下 可以 能不能 最好 最好能 关于 相关';
  KW_MOVIE = '电影 影片 电视剧 剧集 美剧 英剧 日剧 韩剧 动漫 动画 movie film series 1080p 2160p 4k bluray blu-ray web-dl webdl hdrip remux hdtv x264 x265 hevc 字幕 中字 双语 subtitle s00 s01 s02 season bdrip dvdrip 豆瓣 imdb tmdb 预告 磁力 magnet 种子';
  KW_VIDEO = '视频 video 课程 course bilibili b站 youtube 油管 在线观看 播放 mv vlog 直播 录播 mp4 mkv flv webm avi mov 演示 demo';
  KW_DOC = '文档 doc document documentation docs manual 手册 说明书 教程 tutorial pdf 论文 paper arxiv 报告 report 白皮书 规范 spec 指南 guide book 电子书 ebook 参考文献 ppt 模板 api';
  KW_FILE = '文件 下载 download 网盘 云盘 种子 torrent 磁力 magnet ed2k rar zip 7z iso exe apk dmg 绿色版 便携版 破解 激活 镜像 资源';
  KW_SOFT = '软件 software app 应用 客户端 client github 安装包 installer setup exe msi apk dmg deb rpm portable 插件 plugin 开源 open source release 版本';
  EXT_DOC = '.pdf .doc .docx .xls .xlsx .ppt .pptx .md .epub .mobi .azw3 .txt .csv .rtf .odt';
  EXT_ARCHIVE = '.rar .zip .7z .tar .gz .iso .exe .msi .apk .dmg .deb .rpm .bin .img';
  EXT_VIDEO = '.mp4 .mkv .avi .mov .wmv .flv .webm .ts .m2ts .rmvb';

function IntentIndex(const KeyOrLabel: string): Integer;
var
  I: Integer;
  S: string;
begin
  S := Trim(KeyOrLabel);
  for I := 0 to INTENT_COUNT - 1 do
    if SameText(S, IntentKeys[I]) or (S = IntentLabels[I]) then Exit(I);
  Result := 0;
end;

function CountKwHits(const Text, KwList: string): Integer;
var
  Arr: TStringArray;
  I: Integer;
begin
  Result := 0;
  Arr := SplitWords(KwList);
  for I := 0 to High(Arr) do
    if PosTextCI(Arr[I], Text) > 0 then Inc(Result);
end;

function DetectIntent(const Query: string): Integer;
var
  Q: string;
  nM, nV, nD, nF, nS: Integer;
begin
  Q := LowerCase(Query);
  nM := CountKwHits(Q, KW_MOVIE);
  nV := CountKwHits(Q, KW_VIDEO);
  nD := CountKwHits(Q, KW_DOC);
  nF := CountKwHits(Q, KW_FILE);
  nS := CountKwHits(Q, KW_SOFT);
  if (nM > 0) and (nM >= nV) and (nM >= nD) and (nM >= nS) then Exit(4);
  if (nV > 0) and (nV >= nD) and (nV >= nS) then Exit(5);
  if (nS > 0) and (nS >= nD) then Exit(6);
  if nD > 0 then Exit(2);
  if nF > 0 then Exit(3);
  Result := 1;
end;

function EffectiveIntent(const SelectedIndex: Integer; const Query: string): Integer;
begin
  if (SelectedIndex <= 0) or (SelectedIndex >= INTENT_COUNT) then
    Result := DetectIntent(Query)
  else
    Result := SelectedIndex;
end;

function QueryTerms(const Query: string): TStringArray;
var
  Ws: TStringArray;
  I, J, L: Integer;
  W, Sub: string;
  Stops: TStringArray;
  IsStop: Boolean;

  procedure Push(const T: string);
  var
    K: Integer;
  begin
    if T = '' then Exit;
    for K := 0 to High(Result) do
      if SameText(Result[K], T) then Exit;
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := T;
  end;

  function HasCJK(const S: string): Boolean;
  var
    K: Integer;
  begin
    for K := 1 to Length(S) do
      if Byte(S[K]) >= $E4 then Exit(True); // rough UTF-8 CJK lead bytes
    Result := False;
  end;

begin
  Result := nil;
  Ws := SplitWords(Query);
  Stops := SplitWords(STOP_WORDS);
  for I := 0 to High(Ws) do
  begin
    W := Trim(Ws[I]);
    if W = '' then Continue;
    IsStop := False;
    for J := 0 to High(Stops) do
      if SameText(W, Stops[J]) then begin IsStop := True; Break; end;
    if IsStop then Continue;
    L := UTF8Length(W);
    if HasCJK(W) then
    begin
      if (L >= 2) and (L <= 8) then Push(W);
      if L >= 3 then
        for J := 1 to L - 1 do
        begin
          Sub := UTF8Copy(W, J, 2);
          Sub := StringReplace(Sub, ' ', '', [rfReplaceAll]);
          Push(Sub);
        end;
    end
    else
    begin
      if L >= 2 then Push(LowerCase(W));
    end;
  end;
  if Length(Result) = 0 then
  begin
    SetLength(Result, 1);
    Result[0] := Trim(Query);
  end;
end;

function FirstExtHit(const Text, ExtList: string): string;
var
  Exts: TStringArray;
  I: Integer;
  T: string;
begin
  Result := '';
  T := LowerCase(Text);
  Exts := SplitWords(ExtList);
  for I := 0 to High(Exts) do
    if Pos(Exts[I], T) > 0 then Exit(Exts[I]);
end;

function ScoreItem(const Query: string; IntentIdx: Integer; const Cfg: TSearchConfig;
  const It: TSearchItem; out Reasons: string): Double;
var
  Terms: TStringArray;
  I, HitT, HitS: Integer;
  TitleL, SnipL, AllL, QL, ExtHit: string;
  S, Bonus: Double;
  nKw: Integer;
  KW: string;
begin
  Reasons := '';
  Terms := QueryTerms(Query);
  TitleL := LowerCase(It.Title);
  SnipL := LowerCase(It.Snippet + ' ' + It.Excerpt + ' ' + It.Magnet);
  AllL := TitleL + ' ' + LowerCase(It.Url) + ' ' + SnipL;
  QL := LowerCase(Trim(Query));
  HitT := 0;
  HitS := 0;
  for I := 0 to High(Terms) do
  begin
    if PosTextCI(Terms[I], TitleL) > 0 then Inc(HitT);
    if PosTextCI(Terms[I], It.Snippet + ' ' + It.Excerpt) > 0 then Inc(HitS);
  end;
  S := 0.0;
  if QL <> '' then
  begin
    if (Length(QL) <= 60) and (Pos(QL, AllL) > 0) then
    begin
      S := S + 0.32;
      Reasons := Reasons + '整句命中；';
    end;
    S := S + 0.32 * (HitT / Length(Terms));
    S := S + 0.12 * (HitS / Length(Terms));
    Reasons := Reasons + Format('词覆盖 标题%d/%d 摘要%d/%d；', [HitT, Length(Terms), HitS, Length(Terms)]);
  end;

  { Engine-kind compatibility }
  if It.Kind = 'magnet' then
  begin
    if (IntentIdx = 3) or (IntentIdx = 4) or (IntentIdx = 5) then
    begin
      S := S + 0.22;
      Reasons := Reasons + '磁力来源；';
    end
    else if IntentIdx = 1 then
    begin
      S := S - 0.08;
    end;
  end
  else if It.Kind = 'api' then
  begin
    if (IntentIdx = 2) or (IntentIdx = 6) or (IntentIdx = 1) then
    begin
      S := S + 0.08;
      Reasons := Reasons + '开放API来源；';
    end;
  end
  else
  begin
    if IntentIdx = 4 then S := S - 0.05;
  end;

  { Intent evidence in title / url / snippet }
  bonus := 0.0;
  case IntentIdx of
    2: KW := KW_DOC;
    3: KW := KW_FILE;
    4: KW := KW_MOVIE;
    5: KW := KW_VIDEO;
    6: KW := KW_SOFT;
  else
    KW := '';
  end;
  if KW <> '' then
  begin
    nKw := CountKwHits(AllL, KW);
    if nKw > 0 then
    begin
      if nKw > 4 then nKw := 4;
      bonus := 0.05 * nKw;
      Reasons := Reasons + Format('意图词%d命中；', [nKw]);
    end;
    if IntentIdx = 2 then
    begin
      ExtHit := FirstExtHit(AllL, EXT_DOC);
      if ExtHit <> '' then
      begin
        bonus := bonus + 0.10;
        Reasons := Reasons + '扩展名 ' + ExtHit + '；';
      end;
    end;
    if (IntentIdx = 3) or (IntentIdx = 4) or (IntentIdx = 5) then
    begin
      ExtHit := FirstExtHit(AllL, EXT_ARCHIVE + ' ' + EXT_VIDEO);
      if ExtHit <> '' then
      begin
        bonus := bonus + 0.10;
        Reasons := Reasons + '扩展名 ' + ExtHit + '；';
      end;
    end;
    if IntentIdx = 6 then
    begin
      if (It.Engine = 'github') and (It.Kind = 'api') then bonus := bonus + 0.12;
      ExtHit := FirstExtHit(AllL, EXT_ARCHIVE);
      if ExtHit <> '' then
      begin
        bonus := bonus + 0.05;
        Reasons := Reasons + '扩展名 ' + ExtHit + '；';
      end;
    end;
  end;
  if It.Magnet <> '' then
  begin
    bonus := bonus + 0.12;
    Reasons := Reasons + '已取到 magnet；';
  end;
  S := S + bonus;

  { Mismatch penalties }
  if (IntentIdx = 2) then
  begin
    if CountKwHits(AllL, '电影 磁力 torrent 种子 破解') > 0 then S := S - 0.18;
  end;
  if (IntentIdx = 1) and (It.Kind = 'magnet') then S := S - 0.10;

  if S < 0 then S := 0;
  if S > 1.5 then S := 1.5;
  S := Round(S * 1000) / 1000;
  Result := S;
end;

function LastFeedbackFor(const Entries: TFeedbackEntryArray; const Query, Url: string): string;
var
  I: Integer;
begin
  Result := '';
  for I := High(Entries) downto 0 do
    if (Entries[I].Url = Url) and SameText(Trim(Entries[I].Query), Trim(Query)) then
      Exit(Entries[I].Verdict);
end;

procedure ApplyRules(const Query: string; IntentIdx: Integer; const Cfg: TSearchConfig;
  var Items: TSearchItemArray);
var
  I, K: Integer;
  It: TSearchItem;
  Reasons, Verdict: string;
  Hay: string;
  Sc: Double;
  Fb: TFeedbackEntryArray;
  IncHit, ExcHit: Boolean;
  IncWord, ExcWord: string;
begin
  Fb := nil;
  if Cfg.Filter.UseFeedback then Fb := LoadFeedback;
  for I := 0 to High(Items) do
  begin
    It := Items[I];
    It.BlockReason := '';
    Verdict := '';
    Hay := It.Title + ' ' + It.Snippet + ' ' + It.Excerpt + ' ' + It.Url + ' ' + It.PageTitle;
    Sc := ScoreItem(Query, IntentIdx, Cfg, It, Reasons);
    It.Score := Sc;
    It.Cat := IntentLabels[IntentIdx];
    It.CatReason := Reasons;

    { User feedback learning }
    if Fb <> nil then
    begin
      Verdict := LastFeedbackFor(Fb, Query, It.Url);
      if Verdict = 'down' then
      begin
        It.BlockReason := '反馈过滤：你标记过“不相关”';
        It.Matched := False;
      end
      else if Verdict = 'up' then
      begin
        It.Score := Round((It.Score + 0.35) * 1000) / 1000;
        It.CatReason := It.CatReason + '反馈加权（有用）；';
        Sc := It.Score;
      end;
    end;

    { Hard include / exclude words }
    IncHit := Length(Cfg.Filter.IncludeWords) = 0;
    IncWord := '';
    for K := 0 to High(Cfg.Filter.IncludeWords) do
      if PosTextCI(Cfg.Filter.IncludeWords[K], Hay) > 0 then
      begin
        IncHit := True;
        IncWord := Cfg.Filter.IncludeWords[K];
        Break;
      end;
    ExcHit := False;
    ExcWord := '';
    for K := 0 to High(Cfg.Filter.ExcludeWords) do
      if PosTextCI(Cfg.Filter.ExcludeWords[K], Hay) > 0 then
      begin
        ExcHit := True;
        ExcWord := Cfg.Filter.ExcludeWords[K];
        Break;
      end;

    if It.BlockReason = '' then
    begin
      if not IncHit then
        It.BlockReason := '未包含必须词（' + JoinWords(Cfg.Filter.IncludeWords, '/') + '）'
      else if ExcHit then
        It.BlockReason := '命中排除词：' + ExcWord
      else if Sc < Cfg.Filter.MinScore then
        It.BlockReason := Format('得分 %.2f 低于阈值 %.2f', [Sc, Cfg.Filter.MinScore]);
    end;
    if It.BlockReason = '' then
    begin
      It.Matched := True;
      if Verdict = 'up' then It.BlockReason := '';
    end
    else
      It.Matched := False;
    Items[I] := It;
  end;
end;

function CountMatched(const Items: TSearchItemArray): Integer;
var
  I: Integer;
begin
  Result := 0;
  for I := 0 to High(Items) do
    if Items[I].Matched then Inc(Result);
end;

function TopMatchedIndex(const Items: TSearchItemArray): Integer;
var
  I: Integer;
  Best: Double;
begin
  Result := -1;
  Best := -1;
  for I := 0 to High(Items) do
    if Items[I].Matched and (Items[I].Score > Best) then
    begin
      Best := Items[I].Score;
      Result := I;
    end;
end;

end.