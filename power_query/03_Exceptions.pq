let
    Safe = (x as any) as text =>
        let t = if x = null then "" else Text.From(x, "en-US"), trimmed = Text.TrimStart(t, {" ", "#(tab)", "#(cr)", "#(lf)"}),
            danger = {"=", "+", "-", "@", "#(tab)", "#(cr)", "#(lf)"},
            risky = Text.StartsWith(t, "'") or List.AnyTrue(List.Transform(danger, (p) => Text.StartsWith(t, p) or Text.StartsWith(trimmed, p)))
        in if risky then "'" & t else t,
    Rows = Table.SelectRows(RFM_Transactions_Classified, each not [__eligible]),
    WithAmount = Table.AddColumn(Rows, "__amount_gbp", each if [__cents] = null then null else [__cents] / 100, type nullable number),
    Picked = Table.SelectColumns(WithAmount, {"__row", "__tid", "__customer", "purchase_date", "__amount_gbp", "net_amount", "__currency", "return_flag", "__reason", "__type", "__country"}),
    Renamed = Table.RenameColumns(Picked, {{"__row", "input_row_num"}, {"__tid", "transaction_id"}, {"__customer", "customer_key"}, {"net_amount", "raw_net_amount"}, {"__amount_gbp", "net_amount"}, {"__currency", "currency"}, {"__reason", "exception_reason"}, {"__type", "txn_type"}, {"__country", "country"}}),
    Escaped = Table.TransformColumns(Renamed, List.Transform({"transaction_id", "customer_key", "purchase_date", "raw_net_amount", "currency", "return_flag", "txn_type", "country"}, each {_, Safe, type text})),
    Sorted = Table.Sort(Escaped, {{"input_row_num", Order.Ascending}})
in
    Sorted
