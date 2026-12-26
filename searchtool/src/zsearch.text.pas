unit ZSearch.Text;

{ Text helpers: HTML entity decoding, tag stripping, URL helpers, UTF-8 aware
  tokenizer, paragraph-aware chunking, BM25 ranking, page extraction and links. }

{$mode objfpc}{$H+}

interface

uses
  SysUtils, Classes, LazUTF8, RegExpr;

type
  TDoubleArray = array of Double;

function WsCollapse(const S: string): string;
function HtmlUnescape(const S: string): string;
function StripTagsFrag(const S: string): string;
function UrlEncode(const S: string; PlusForSpace: Boolean = False): string;
function UrlDecode(const S: string; PlusAsSpace: Boolean = True): string;
function HtmlEscape(const S: string): string;
function NormalizeUrl(const Url: string): string;
function HostOf(const Url: string): string;
function JoinUrl(const Base, Href: string): string;
function ExtractPage(const Html: string; out Title, Desc, Text: string): Boolean;
function ExtractLinks(const Html, BaseUrl: string): TStringArray;
function Tokenize(const S: string): TStringArray;
function ChunkText(const Text: string; ChunkSize: Integer = 700; Overlap: Integer = 80): TStringArray;
function BM25Scores(const Query: string; const Chunks: TStringArray): TDoubleArray;
function BestExcerpt(const Text, Query: string; MaxLen: Integer = 260): string;
procedure SplitLines(const S: string; out Lines: TStringArray);
function ContainsAny(const Haystack: string; const Needles: TStringArray; out Hit: string): Boolean;
function ContainsTextCI(const Haystack, Needle: string): Boolean;
function PosTextCI(const Needle, Haystack: string): Integer;

implementation

function WsCollapse(const S: string): string;
var
  I: Integer;
  C: Char;
  LastSpace: Boolean;
begin
  Result := '';
  LastSpace := True;
  for I := 1 to Length(S) do
  begin
    C := S[I];
    if (C = ' ') or (C = #9) or (C = #10) or (C = #13) then
    begin
      if not LastSpace then
      begin
        Result := Result + ' ';
        LastSpace := True;
      end;
    end
    else if C >= ' ' then
    begin
      Result := Result + C;
      LastSpace := False;
    end;
  end;
  Result := Trim(Result);
end;

function HtmlUnescape(const S: string): string;
var
  I, J, P: Integer;
  Ent, Name: string;
  Code: Integer;
  U: UnicodeString;
begin
  Result := '';
  I := 1;
  while I <= Length(S) do
  begin
    if S[I] <> '&' then
    begin
      Result := Result + S[I];
      Inc(I);
      Continue;
    end;
    P := 0;
    J := I + 1;
    while (J <= Length(S)) and (J <= I + 12) do
    begin
      if S[J] = ';' then
      begin
        P := J;
        Break;
      end;
      if S[J] = '&' then Break;
      Inc(J);
    end;
    if P = 0 then
    begin
      Result := Result + S[I];
      Inc(I);
      Continue;
    end;
    Ent := Copy(S, I + 1, P - I - 1);
    Name := LowerCase(Ent);
    Code := 0;
    if (Length(Name) >= 2) and (Name[1] = '#') then
    begin
      try
        if (Length(Name) >= 3) and ((Name[2] = 'x') or (Name[2] = 'X')) then
          Code := StrToInt('$' + Copy(Name, 3, MaxInt))
        else
          Code := StrToInt(Copy(Name, 2, MaxInt));
      except
        Code := 0;
      end;
    end
    else if Name = 'amp' then Code := 38
    else if Name = 'lt' then Code := 60
    else if Name = 'gt' then Code := 62
    else if Name = 'quot' then Code := 34
    else if Name = 'apos' then Code := 39
    else if Name = 'nbsp' then Code := 160
    else if Name = 'ensp' then Code := 8194
    else if Name = 'emsp' then Code := 8195
    else if Name = 'hellip' then Code := 8230
    else if Name = 'mdash' then Code := 8212
    else if Name = 'ndash' then Code := 8211
    else if Name = 'ldquo' then Code := 8220
    else if Name = 'rdquo' then Code := 8221
    else if Name = 'lsquo' then Code := 8216
    else if Name = 'rsquo' then Code := 8217
    else if Name = 'middot' then Code := 183
    else if Name = 'bull' then Code := 8226
    else if Name = 'times' then Code := 215
    else if Name = 'copy' then Code := 169
    else if Name = 'reg' then Code := 174
    else if Name = 'laquo' then Code := 171
    else if Name = 'raquo' then Code := 187
    else if Name = 'yen' then Code := 165
    else if Name = 'euro' then Code := 8364
    else if Name = 'deg' then Code := 176;
    if Code > 0 then
    begin
      try
        if Code > $FFFF then
          Result := Result + '?'
        else
        begin
          U := WideChar(Code);
          Result := Result + string(UTF8Encode(U));
        end;
      except
        Result := Result + '?';
      end;
    end
    else
      Result := Result + '&' + Ent + ';';
    I := P + 1;
  end;
end;

function HtmlEscape(const S: string): string;
begin
  Result := StringReplace(S, '&', '&amp;', [rfReplaceAll]);
  Result := StringReplace(Result, '<', '&lt;', [rfReplaceAll]);
  Result := StringReplace(Result, '>', '&gt;', [rfReplaceAll]);
end;

function ReplaceRegEx(const S, Pattern, Replacement: string): string;
var
  R: TRegExpr;
begin
  Result := S;
  R := TRegExpr.Create(Pattern);
  try
    try
      Result := R.Replace(S, Replacement, True);
    except
      Result := S;
    end;
  finally
    R.Free;
  end;
end;

function StripTagsFrag(const S: string): string;
var
  T: string;
begin
  T := ReplaceRegEx(S, '(?is)<script\b[^>]*>.*?</script>', ' ');
  T := ReplaceRegEx(T, '(?is)<style\b[^>]*>.*?</style>', ' ');
  T := ReplaceRegEx(T, '(?is)<noscript\b[^>]*>.*?</noscript>', ' ');
  T := ReplaceRegEx(T, '<[^>]+>', ' ');
  T := HtmlUnescape(T);
  Result := WsCollapse(T);
end;

function UrlEncode(const S: string; PlusForSpace: Boolean = False): string;
const
  HexDigits = '0123456789ABCDEF';
var
  I: Integer;
  C: Char;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    C := S[I];
    if C in ['A'..'Z', 'a'..'z', '0'..'9', '-', '_', '.', '~'] then
      Result := Result + C
    else if C = ' ' then
    begin
      if PlusForSpace then Result := Result + '+' else Result := Result + '%20';
    end
    else
      Result := Result + '%' + HexDigits[(Ord(C) shr 4) + 1] + HexDigits[(Ord(C) and 15) + 1];
  end;
end;

function HexVal(C: Char): Integer;
begin
  case C of
    '0'..'9': Result := Ord(C) - Ord('0');
    'a'..'f': Result := Ord(C) - Ord('a') + 10;
    'A'..'F': Result := Ord(C) - Ord('A') + 10;
  else
    Result := -1;
  end;
end;

function UrlDecode(const S: string; PlusAsSpace: Boolean = True): string;
var
  I, H1, H2: Integer;
  C: Char;
begin
  Result := '';
  I := 1;
  while I <= Length(S) do
  begin
    C := S[I];
    if (C = '%') and (I + 2 <= Length(S)) then
    begin
      H1 := HexVal(S[I + 1]);
      H2 := HexVal(S[I + 2]);
      if (H1 >= 0) and (H2 >= 0) then
      begin
        Result := Result + Chr(H1 * 16 + H2);
        Inc(I, 3);
        Continue;
      end;
    end;
    if (C = '+') and PlusAsSpace then
      Result := Result + ' '
    else
      Result := Result + C;
    Inc(I);
  end;
end;

function HostOf(const Url: string): string;
var
  P, Q: Integer;
  T: string;
begin
  Result := '';
  T := Trim(Url);
  P := Pos('://', T);
  if P > 0 then T := Copy(T, P + 3, MaxInt)
  else T := T;
  Q := Length(T) + 1;
  if Pos('/', T) > 0 then Q := Pos('/', T);
  if (Pos('?', T) > 0) and (Pos('?', T) < Q) then Q := Pos('?', T);
  if (Pos('#', T) > 0) and (Pos('#', T) < Q) then Q := Pos('#', T);
  T := LowerCase(Copy(T, 1, Q - 1));
  P := Pos('@', T);
  if P > 0 then T := Copy(T, P + 1, MaxInt);
  P := Pos(':', T);
  if P > 0 then T := Copy(T, 1, P - 1);
  if Copy(T, 1, 4) = 'www.' then T := Copy(T, 5, MaxInt);
  Result := T;
end;

function NormalizeUrl(const Url: string): string;
var
  Raw, Scheme, Rest, HostPort, Path, Query, Param, Key: string;
  P, Q, I: Integer;
  Parts: TStringArray;
begin
  Raw := Trim(Url);
  if Raw = '' then Exit('');
  if Pos('magnet:', LowerCase(Raw)) = 1 then
  begin
    { magnet links: dedupe by infohash when present }
    P := Pos('btih:', Raw);
    if P > 0 then
      Result := 'magnet:' + LowerCase(Copy(Raw, P + 5, 40))
    else
      Result := LowerCase(Raw);
    Exit;
  end;
  P := Pos('://', Raw);
  if P <= 0 then Exit(LowerCase(Raw));
  Scheme := LowerCase(Copy(Raw, 1, P - 1));
  Rest := Copy(Raw, P + 3, MaxInt);
  P := Pos('#', Rest);
  if P > 0 then Rest := Copy(Rest, 1, P - 1);
  Query := '';
  P := Pos('?', Rest);
  if P > 0 then
  begin
    Query := Copy(Rest, P + 1, MaxInt);
    Rest := Copy(Rest, 1, P - 1);
  end;
  P := Pos('/', Rest);
  if P > 0 then
  begin
    HostPort := Copy(Rest, 1, P - 1);
    Path := Copy(Rest, P, MaxInt);
  end
  else
  begin
    HostPort := Rest;
    Path := '/';
  end;
  HostPort := LowerCase(HostPort);
  if Copy(HostPort, 1, 4) = 'www.' then HostPort := Copy(HostPort, 5, MaxInt);
  if (Length(HostPort) > 4) and (Copy(HostPort, Length(HostPort) - 3, 4) = ':443') then
    HostPort := Copy(HostPort, 1, Length(HostPort) - 4);
  if (Length(HostPort) > 3) and (Copy(HostPort, Length(HostPort) - 2, 3) = ':80') then
    HostPort := Copy(HostPort, 1, Length(HostPort) - 3);
  while Pos('//', Path) > 0 do
    Path := StringReplace(Path, '//', '/', [rfReplaceAll]);
  while (Length(Path) > 1) and (Path[Length(Path)] = '/') do
    Path := Copy(Path, 1, Length(Path) - 1);
  if Query <> '' then
  begin
    { drop tracking parameters }
    Parts := nil;
    I := 0;
    repeat
      P := Pos('&', Query);
      if P > 0 then
      begin
        Param := Copy(Query, 1, P - 1);
        Delete(Query, 1, P);
      end
      else
      begin
        Param := Query;
        Query := '';
        I := 1;
      end;
      Q := Pos('=', Param);
      if Q > 0 then Key := LowerCase(Copy(Param, 1, Q - 1)) else Key := LowerCase(Param);
      if (Key <> '') and (Copy(Key, 1, 4) <> 'utm_') and (Key <> 'spm') and (Key <> 'from') and (Key <> 'ref') then
      begin
        SetLength(Parts, Length(Parts) + 1);
        Parts[High(Parts)] := Param;
      end;
    until I = 1;
    Query := '';
    for I := 0 to High(Parts) do
    begin
      if I > 0 then Query := Query + '&';
      Query := Query + Parts[I];
    end;
  end;
  Result := Scheme + '://' + HostPort + Path;
  if Query <> '' then Result := Result + '?' + Query;
end;

function JoinUrl(const Base, Href: string): string;
var
  H, B, Scheme, Host: string;
  P: Integer;
begin
  H := Trim(Href);
  if H = '' then Exit('');
  if (Pos('http://', LowerCase(H)) = 1) or (Pos('https://', LowerCase(H)) = 1) then Exit(H);
  if Copy(H, 1, 2) = '//' then Exit('https:' + H);
  B := Trim(Base);
  P := Pos('://', B);
  if P <= 0 then Exit(H);
  Scheme := Copy(B, 1, P + 2);
  Host := Copy(B, P + 3, MaxInt);
  P := Pos('/', Host);
  if P > 0 then Host := Copy(Host, 1, P - 1);
  if H[1] = '/' then Exit(Scheme + Host + H);
  { relative to base directory }
  P := LastDelimiter('/', B);
  if P > Length(Scheme) + Length(Host) then
    Result := Copy(B, 1, P) + H
  else
    Result := Scheme + Host + '/' + H;
end;

procedure SplitLines(const S: string; out Lines: TStringArray);
var
  Cur: string;
  I: Integer;
begin
  Lines := nil;
  Cur := '';
  for I := 1 to Length(S) do
  begin
    if S[I] = #10 then
    begin
      Cur := Trim(Cur);
      if Cur <> '' then
      begin
        SetLength(Lines, Length(Lines) + 1);
        Lines[High(Lines)] := Cur;
      end;
      Cur := '';
    end
    else if S[I] <> #13 then
      Cur := Cur + S[I];
  end;
  Cur := Trim(Cur);
  if Cur <> '' then
  begin
    SetLength(Lines, Length(Lines) + 1);
    Lines[High(Lines)] := Cur;
  end;
end;

function FirstReGroup(const Pattern, Text: string; out Match: string): Boolean;
var
  R: TRegExpr;
begin
  Result := False;
  Match := '';
  R := TRegExpr.Create(Pattern);
  try
    try
      if R.Exec(Text) then
      begin
        if R.SubExprMatchCount >= 1 then Match := R.Match[1]
        else Match := R.Match[0];
        Result := True;
      end;
    except
      Result := False;
    end;
  finally
    R.Free;
  end;
end;

function ExtractPage(const Html: string; out Title, Desc, Text: string): Boolean;
var
  T, M, Body: string;
  P: Integer;
  Lines, OutLines: TStringArray;
  I: Integer;
begin
  Result := False;
  Title := '';
  Desc := '';
  Text := '';
  if Trim(Html) = '' then Exit;
  T := Html;
  if FirstReGroup('(?is)<title[^>]*>(.*?)</title>', T, M) then
    Title := WsCollapse(HtmlUnescape(M));
  if Pos('<meta', LowerCase(T)) > 0 then
  begin
    if FirstReGroup('(?is)<meta[^>]+name\s*=\s*["'']description["''][^>]*content\s*=\s*["'']([^"'']*)["'']', T, M) then
      Desc := WsCollapse(HtmlUnescape(M))
    else if FirstReGroup('(?is)<meta[^>]+property\s*=\s*["'']og:description["''][^>]*content\s*=\s*["'']([^"'']*)["'']', T, M) then
      Desc := WsCollapse(HtmlUnescape(M));
  end;
  Body := ReplaceRegEx(T, '(?is)<script\b[^>]*>.*?</script>', ' ');
  Body := ReplaceRegEx(Body, '(?is)<style\b[^>]*>.*?</style>', ' ');
  Body := ReplaceRegEx(Body, '(?is)<noscript\b[^>]*>.*?</noscript>', ' ');
  Body := ReplaceRegEx(Body, '(?is)<svg\b[^>]*>.*?</svg>', ' ');
  Body := ReplaceRegEx(Body, '(?is)<head\b[^>]*>.*?</head>', ' ');
  Body := ReplaceRegEx(Body, '(?i)<(br|/p|/div|/li|/tr|/h[1-6]|/section|/article|/blockquote|/pre)\b[^>]*>', #10);
  Body := ReplaceRegEx(Body, '(?i)<(p|div|li|tr|h[1-6]|section|article|blockquote|pre)\b[^>]*>', #10);
  Body := ReplaceRegEx(Body, '(?s)<[^>]+>', ' ');
  Body := HtmlUnescape(Body);
  SplitLines(Body, Lines);
  OutLines := nil;
  for I := 0 to High(Lines) do
  begin
    M := WsCollapse(Lines[I]);
    if M = '' then Continue;
    if (Length(OutLines) > 0) and (OutLines[High(OutLines)] = M) then Continue;
    SetLength(OutLines, Length(OutLines) + 1);
    OutLines[High(OutLines)] := M;
  end;
  Text := '';
  for I := 0 to High(OutLines) do
  begin
    if Length(Text) > 24000 then Break;
    if I > 0 then Text := Text + #10;
    Text := Text + OutLines[I];
  end;
  P := Length(Text);
  Result := P > 0;
end;

function ExtractLinks(const Html, BaseUrl: string): TStringArray;
var
  R: TRegExpr;
  Href, Txt, AbsU: string;
begin
  Result := nil;
  R := TRegExpr.Create('(?is)<a[^>]+href\s*=\s*["'']([^"'']+)["''][^>]*>(.*?)</a>');
  try
    try
      if R.Exec(Html) then
        repeat
          Href := Trim(HtmlUnescape(R.Match[1]));
          Txt := StripTagsFrag(R.Match[2]);
          if (Href <> '') and (Copy(Href, 1, 1) <> '#') and (Copy(LowerCase(Href), 1, 11) <> 'javascript:') then
          begin
            AbsU := JoinUrl(BaseUrl, Href);
            if (Pos('http://', LowerCase(AbsU)) = 1) or (Pos('https://', LowerCase(AbsU)) = 1) then
            begin
              SetLength(Result, Length(Result) + 1);
              if Txt <> '' then Result[High(Result)] := AbsU + #9 + Txt
              else Result[High(Result)] := AbsU;
            end;
          end;
        until not R.ExecNext;
    except
    end;
  finally
    R.Free;
  end;
end;

function IsCjk(C: WideChar): Boolean;
begin
  Result := Ord(C) >= $2E80;
end;

function Tokenize(const S: string): TStringArray;
var
  W: UnicodeString;
  I, J, Len: Integer;
  Cur: string;
  RunStart: Integer;
  Run: UnicodeString;

  procedure AddTok(const T: string);
  begin
    if T = '' then Exit;
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := T;
  end;

begin
  Result := nil;
  if S = '' then Exit;
  W := UTF8ToUTF16(LowerCase(S));
  Len := Length(W);
  I := 1;
  while I <= Len do
  begin
    if IsCjk(W[I]) then
    begin
      RunStart := I;
      while (I <= Len) and IsCjk(W[I]) do Inc(I);
      Run := Copy(W, RunStart, I - RunStart);
      if Length(Run) = 1 then
        AddTok(UTF8Encode(Run))
      else
        for J := 1 to Length(Run) - 1 do
          AddTok(UTF8Encode(Copy(Run, J, 2)));
    end
    else if (W[I] in ['a'..'z', 'A'..'Z', '0'..'9', '_']) then
    begin
      Cur := '';
      while (I <= Len) and (W[I] in ['a'..'z', 'A'..'Z', '0'..'9', '_']) do
      begin
        Cur := Cur + Char(Ord(W[I]));
        Inc(I);
      end;
      if Length(Cur) >= 2 then AddTok(Cur);
    end
    else
      Inc(I);
  end;
end;

function ChunkText(const Text: string; ChunkSize: Integer = 700; Overlap: Integer = 80): TStringArray;
var
  Paras: TStringArray;
  I: Integer;
  Cur, P, Tail: string;

  procedure Flush;
  begin
    if Trim(Cur) = '' then Exit;
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := Trim(Cur);
    if Overlap > 0 then
    begin
      if Length(Cur) > Overlap then Tail := Copy(Cur, Length(Cur) - Overlap + 1, Overlap)
      else Tail := Cur;
      Cur := Tail;
    end
    else
      Cur := '';
  end;

begin
  Result := nil;
  if Trim(Text) = '' then Exit;
  if ChunkSize < 100 then ChunkSize := 100;
  SplitLines(Text, Paras);
  Cur := '';
  for I := 0 to High(Paras) do
  begin
    P := Paras[I];
    while Length(P) > ChunkSize do
    begin
      Flush;
      Cur := Cur + Copy(P, 1, ChunkSize);
      Flush;
      Delete(P, 1, ChunkSize - Overlap);
    end;
    if Length(Cur) + Length(P) + 1 > ChunkSize then
      Flush;
    if Cur <> '' then Cur := Cur + #10 + P else Cur := P;
  end;
  if Trim(Cur) <> '' then
  begin
    SetLength(Result, Length(Result) + 1);
    Result[High(Result)] := Trim(Cur);
  end;
end;

function BM25Scores(const Query: string; const Chunks: TStringArray): TDoubleArray;
var
  QRaw, QTok: TStringArray;
  DocToks: array of TStringArray;
  DocLen: array of Integer;
  Df: array of Integer;
  N, I, J, K, Tf: Integer;
  Avg, K1, B, Score, IdF, Denom: Double;

  function FindTok(const Arr: TStringArray; const T: string): Integer;
  var
    X: Integer;
  begin
    for X := 0 to High(Arr) do
      if Arr[X] = T then Exit(X);
    Result := -1;
  end;

  procedure AddUnique(var Arr: TStringArray; const T: string);
  begin
    if FindTok(Arr, T) >= 0 then Exit;
    SetLength(Arr, Length(Arr) + 1);
    Arr[High(Arr)] := T;
  end;

begin
  SetLength(Result, Length(Chunks));
  for I := 0 to High(Chunks) do Result[I] := 0;
  QRaw := Tokenize(Query);
  if (Length(QRaw) = 0) or (Length(Chunks) = 0) then Exit;
  QTok := nil;
  for I := 0 to High(QRaw) do
    AddUnique(QTok, QRaw[I]);
  N := Length(Chunks);
  SetLength(DocToks, N);
  SetLength(DocLen, N);
  SetLength(Df, Length(QTok));
  for I := 0 to N - 1 do
  begin
    DocToks[I] := Tokenize(Chunks[I]);
    DocLen[I] := Length(DocToks[I]);
    for J := 0 to High(QTok) do
      if FindTok(DocToks[I], QTok[J]) >= 0 then Inc(Df[J]);
  end;
  Avg := 1;
  for I := 0 to N - 1 do Avg := Avg + DocLen[I];
  Avg := Avg / N;
  if Avg <= 0 then Avg := 1;
  K1 := 1.5;
  B := 0.75;
  for I := 0 to N - 1 do
  begin
    Score := 0;
    for J := 0 to High(QTok) do
    begin
      Tf := 0;
      for K := 0 to High(DocToks[I]) do
        if DocToks[I][K] = QTok[J] then Inc(Tf);
      if Tf = 0 then Continue;
      { BM25 idf with smoothing }
      IdF := Ln(1 + (N - Df[J] + 0.5) / (Df[J] + 0.5));
      if IdF < 0 then IdF := 0;
      Denom := Tf + K1 * (1 - B + B * DocLen[I] / Avg);
      Score := Score + IdF * (Tf * (K1 + 1)) / Denom;
    end;
    Result[I] := Score;
  end;
end;

function BestExcerpt(const Text, Query: string; MaxLen: Integer = 260): string;
var
  Chunks: TStringArray;
  Scores: TDoubleArray;
  I, Best: Integer;
begin
  Result := '';
  if Trim(Text) = '' then Exit;
  Chunks := ChunkText(Text, MaxLen, 0);
  if Length(Chunks) = 0 then Exit;
  Scores := BM25Scores(Query, Chunks);
  Best := 0;
  for I := 1 to High(Scores) do
    if Scores[I] > Scores[Best] then Best := I;
  Result := WsCollapse(Chunks[Best]);
  if Length(Result) > MaxLen then Result := Copy(Result, 1, MaxLen) + '…';
end;

function PosTextCI(const Needle, Haystack: string): Integer;
begin
  if (Needle = '') or (Haystack = '') then Exit(0);
  Result := Pos(LowerCase(Needle), LowerCase(Haystack));
end;

function ContainsTextCI(const Haystack, Needle: string): Boolean;
begin
  Result := PosTextCI(Needle, Haystack) > 0;
end;

function ContainsAny(const Haystack: string; const Needles: TStringArray; out Hit: string): Boolean;
var
  I: Integer;
begin
  Result := False;
  Hit := '';
  for I := 0 to High(Needles) do
    if (Needles[I] <> '') and (PosTextCI(Needles[I], Haystack) > 0) then
    begin
      Hit := Needles[I];
      Exit(True);
    end;
end;

end.