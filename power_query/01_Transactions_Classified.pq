let
    P = RFM_Parameters,
    Csv = Csv.Document(File.Contents(P[FilePath]), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Header = if Table.IsEmpty(Csv) then error "The CSV has no header row." else List.Transform(Record.FieldValues(Csv{0}), each if _ = null then "" else Text.From(_)),
    Required = {"transaction_id", "customer_key", "purchase_date", "net_amount", "currency", "return_flag"},
    CheckedHeader = if List.Count(List.Distinct(Header)) <> List.Count(Header) then error "Duplicate CSV headers are not allowed." else if not List.ContainsAll(Header, Required) then error "CSV missing one or more required columns." else Header,
    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars=true]),
    Checked = if List.Count(CheckedHeader) < List.Count(Required) then error "Invalid CSV header." else Promoted,
    AsText = Table.TransformColumnTypes(Checked, List.Transform(Table.ColumnNames(Checked), each {_, type text}), "en-US"),
    Extras = List.RemoveItems(Table.ColumnNames(AsText), Required),
    OptionalType = if Table.HasColumns(AsText, "txn_type") then AsText else Table.AddColumn(AsText, "txn_type", each "", type text),
    OptionalCountry = if Table.HasColumns(OptionalType, "country") then OptionalType else Table.AddColumn(OptionalType, "country", each "", type text),
    Indexed = Table.Buffer(Table.AddIndexColumn(OptionalCountry, "__row", 1, 1, Int64.Type)),
    Clean = (x as any) as text => if x = null then "" else Text.Trim(Text.From(x, "en-US")),
    ParseDate = (x as any) as nullable date =>
        let raw = Clean(x), d = try Date.FromText(raw, [Format="yyyy-MM-dd", Culture="en-US"]) otherwise null
        in if d = null then null else if Date.ToText(d, [Format="yyyy-MM-dd", Culture="en-US"]) = raw then d else null,
    ParseFlag = (x as any) as nullable logical =>
        let raw = Text.Lower(Clean(x))
        in if List.Contains({"true", "1", "yes", "y", "t"}, raw) then true else if List.Contains({"false", "0", "no", "n", "f"}, raw) then false else null,
    ParseCents = (x as any) as nullable number =>
        let raw = Clean(x), body = if Text.StartsWith(raw, "+") or Text.StartsWith(raw, "-") then Text.Range(raw, 1) else raw,
            parts = Text.Split(body, "."), left = parts{0}, right = if List.Count(parts) = 2 then parts{1} else "",
            valid = List.Count(parts) <= 2 and Text.Length(left & right) > 0 and Text.Select(left, {"0".."9"}) = left and Text.Select(right, {"0".."9"}) = right and Text.Length(Text.TrimEnd(right, {"0"})) <= 2,
            n = if valid then (try Number.FromText(raw, "en-US") otherwise null) else null
        in if n = null then null else if Number.Abs(n) > 90000000000 then null else Int64.From(Number.Round(n * 100, 0, RoundingMode.AwayFromZero)),
    Tid = Table.AddColumn(Indexed, "__tid", each Clean([transaction_id]), type text),
    Cust = Table.AddColumn(Tid, "__customer", each Clean([customer_key]), type text),
    Cur = Table.AddColumn(Cust, "__currency", each Text.Upper(Clean([currency])), type text),
    DateCol = Table.AddColumn(Cur, "__date", each ParseDate([purchase_date]), type nullable date),
    Cents = Table.AddColumn(DateCol, "__cents", each ParseCents([net_amount]), Int64.Type),
    AbsByCurrency = Table.Group(Cents, {"__currency"}, {{"total_abs", each let x=List.RemoveNulls([__cents]) in if List.IsEmpty(x) then 0 else List.Sum(List.Transform(x, Number.Abs)), type number}}),
    PrecisionChecked = if List.AnyTrue(List.Transform(AbsByCurrency[total_abs], each _ > 900000000000000)) then error "Per-currency absolute parsed total exceeds the supported pence precision limit." else Cents,
    Flag = Table.AddColumn(PrecisionChecked, "__flag", each ParseFlag([return_flag]), type nullable logical),
    Typ = Table.AddColumn(Flag, "__type", each Text.Upper(Clean([txn_type])), type text),
    Country = Table.AddColumn(Typ, "__country", each if Clean([country]) = "" then "Unspecified" else Clean([country]), type text),
    Signature = Table.AddColumn(Country, "__signature", (row as record) =>
        let d = if row[__date] = null then {"invalid", Clean(row[purchase_date])} else Date.ToText(row[__date], [Format="yyyy-MM-dd", Culture="en-US"]),
            m = if row[__cents] = null then {"invalid", Clean(row[net_amount])} else row[__cents],
            f = if row[__flag] = null then {"invalid", Clean(row[return_flag])} else row[__flag],
            extra = List.Transform(Extras, (c) => {c, Clean(Record.Field(row, c))})
        in Text.FromBinary(Json.FromValue({row[__customer], d, m, row[__currency], f, extra}), TextEncoding.Utf8), type text),
    Buffered = Table.Buffer(Signature),
    Grouped = Table.Group(Buffered, {"__tid"}, {{"__sig_count", each List.Count(List.Distinct([__signature])), Int64.Type}, {"__first", each List.Min([__row]), Int64.Type}}),
    Joined = Table.NestedJoin(Buffered, {"__tid"}, Grouped, {"__tid"}, "__dup", JoinKind.LeftOuter),
    Expanded = Table.ExpandTableColumn(Joined, "__dup", {"__sig_count", "__first"}),
    Reason = Table.AddColumn(Expanded, "__reason", each
        if [__tid] = "" then "MISSING_TRANSACTION_ID"
        else if [__sig_count] > 1 then "CONFLICTING_DUPLICATE_TXN"
        else if [__row] > [__first] then "EXACT_DUPLICATE_TXN"
        else if [__currency] = "" then "MISSING_CURRENCY"
        else if [__currency] <> P[Currency] then "CURRENCY_MISMATCH"
        else if [__date] = null then "INVALID_OR_MISSING_DATE"
        else if [__date] > P[AsOf] then "FUTURE_DATED_TXN"
        else if [__customer] = "" then "MISSING_CUSTOMER_KEY"
        else if [__cents] = null then "INVALID_OR_MISSING_NET_AMOUNT"
        else if [__flag] = null then "INVALID_RETURN_FLAG"
        else if List.Contains({"BAD_DEBT_ADJUSTMENT", "NON_MERCH_ONLY"}, [__type]) or [__cents] = 0 then "ZERO_OR_NON_MERCH_AMOUNT"
        else if ([__flag] and [__cents] > 0) or (not [__flag] and [__cents] < 0) then "SIGN_FLAG_MISMATCH"
        else if [__flag] then "VALID_RETURN" else "VALID_PURCHASE", type text),
    Eligible = Table.AddColumn(Reason, "__eligible", each List.Contains({"VALID_PURCHASE", "VALID_RETURN"}, [__reason]), type logical),
    Universe = Table.AddColumn(Eligible, "__universe", each [__eligible] or ([__reason] = "ZERO_OR_NON_MERCH_AMOUNT" and [__type] <> "BAD_DEBT_ADJUSTMENT"), type logical),
    Sorted = Table.Sort(Universe, {{"__row", Order.Ascending}})
in
    Sorted
