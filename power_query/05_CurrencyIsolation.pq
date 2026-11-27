let
    Source = RFM_Transactions_Classified,
    Safe = (x as text) as text => let stripped = Text.TrimStart(x, {" ", "#(tab)", "#(cr)", "#(lf)"}), danger = {"=", "+", "-", "@", "#(tab)", "#(cr)", "#(lf)"} in if Text.StartsWith(x, "'") or List.AnyTrue(List.Transform(danger, (p) => Text.StartsWith(x,p) or Text.StartsWith(stripped,p))) then "'" & x else x,
    Grouped = Table.Group(Source, {"__currency"}, {{"rows", each _, type table}}),
    Records = Table.AddColumn(Grouped, "metrics", (g as record) =>
        let t=g[rows], good=Table.SelectRows(t, each [__eligible]), bad=Table.SelectRows(t, each not [__eligible]),
            add=(lst as list) as number => let n=List.RemoveNulls(lst) in if List.IsEmpty(n) then 0 else List.Sum(n)
        in [currency=if g[__currency]="" then "<MISSING>" else Safe(g[__currency]), is_reporting_currency=g[__currency]=RFM_Parameters[Currency], total_rows=Table.RowCount(t), eligible_rows=Table.RowCount(good), exception_rows=Table.RowCount(bad), unparseable_amount_rows=Table.RowCount(Table.SelectRows(t, each [__cents]=null)), raw_parsed_net_sum=add(t[__cents])/100, eligible_net_sum=add(good[__cents])/100, quarantined_net_sum=add(bad[__cents])/100], type record),
    Columns = {"currency", "is_reporting_currency", "total_rows", "eligible_rows", "exception_rows", "unparseable_amount_rows", "raw_parsed_net_sum", "eligible_net_sum", "quarantined_net_sum"},
    Expanded = Table.ExpandRecordColumn(Records, "metrics", Columns),
    Output = Table.SelectColumns(Table.Sort(Expanded, {{"__currency", Order.Ascending}}), Columns)
in
    Output
