let
    P = RFM_Parameters,
    Safe = (x as any) as text =>
        let t = if x = null then "" else Text.From(x, "en-US"), trimmed = Text.TrimStart(t, {" ", "#(tab)", "#(cr)", "#(lf)"}),
            danger = {"=", "+", "-", "@", "#(tab)", "#(cr)", "#(lf)"},
            risky = Text.StartsWith(t, "'") or List.AnyTrue(List.Transform(danger, (p) => Text.StartsWith(t, p) or Text.StartsWith(trimmed, p)))
        in if risky then "'" & t else t,
    Universe = Table.SelectRows(RFM_Transactions_Classified, each [__universe]),
    Grouped = Table.Group(Universe, {"__customer"}, {{"rows", each Table.Sort(_, {{"__row", Order.Ascending}}), type table}}),
    Records = Table.AddColumn(Grouped, "features", (g as record) =>
        let t = g[rows], buys = Table.SelectRows(t, each [__reason] = "VALID_PURCHASE"),
            returns = Table.SelectRows(t, each [__reason] = "VALID_RETURN"),
            freq = Table.RowCount(buys), retcount = Table.RowCount(returns),
            gross = if freq = 0 then 0 else List.Sum(buys[__cents]),
            ret = if retcount = 0 then 0 else List.Sum(returns[__cents]), net = gross + ret,
            first = if freq = 0 then null else List.Min(buys[__date]),
            last = if freq = 0 then null else List.Max(buys[__date]),
            days = if last = null then null else Duration.Days(P[AsOf] - last),
            r = if freq = 0 then 0 else if days <= 14 then 5 else if days <= 30 then 4 else if days <= 90 then 3 else if days <= 180 then 2 else 1,
            f = if freq = 0 then 0 else if freq >= 8 then 5 else if freq >= 4 then 4 else if freq >= 3 then 3 else if freq >= 2 then 2 else 1,
            m = if freq = 0 then 0 else if net >= 200000 then 5 else if net >= 100000 then 4 else if net >= 50000 then 3 else if net >= 25000 then 2 else 1,
            code = if freq = 0 then "SEG-08" else if net <= 0 then "SEG-07" else if r >= 4 and f >= 4 and m >= 4 then "SEG-01" else if r >= 3 and f >= 3 and m >= 3 then "SEG-02" else if r >= 4 then "SEG-03" else if r <= 2 and (f >= 4 or m >= 4) then "SEG-04" else if r = 3 then "SEG-05" else "SEG-06",
            codes = {"SEG-01", "SEG-02", "SEG-03", "SEG-04", "SEG-05", "SEG-06", "SEG-07", "SEG-08"},
            names = {"Champions", "Loyal Accounts", "Recent / Promising", "At-Risk High Value", "Cooling / Needs Attention", "Hibernating / Lapsed", "Return-Offset / Net <= 0", "No Valid Purchase"},
            priorities = {"P1 - Retain Key Accounts", "P2 - Account Expansion", "P2 - Second-Order Onboarding", "P1 - Urgent Win-Back Review", "P3 - Mid-Cycle Follow-Up", "P4 - Low-Cost Reactivation", "P3 - Credit & Return Audit", "P4 - Ledger Reconciliation Only"},
            position = List.PositionOf(codes, code)
        in [customer_key=Safe(g[__customer]), as_of_date=Date.ToText(P[AsOf], [Format="yyyy-MM-dd", Culture="en-US"]), currency=P[Currency], country=Safe(t{0}[__country]),
            first_valid_purchase_date=if first=null then "" else Date.ToText(first, [Format="yyyy-MM-dd", Culture="en-US"]),
            last_valid_purchase_date=if last=null then "" else Date.ToText(last, [Format="yyyy-MM-dd", Culture="en-US"]),
            recency_days=days, valid_purchase_count=freq, return_txn_count=retcount, gross_monetary=gross / 100, return_monetary=ret / 100, net_monetary=net / 100,
            r_score=r, f_score=f, m_score=m, rfm_code=Text.From(r)&Text.From(f)&Text.From(m), segment_code=code, segment_name=names{position}, action_priority=priorities{position}], type record),
    OutputColumns = {"customer_key", "as_of_date", "currency", "country", "first_valid_purchase_date", "last_valid_purchase_date", "recency_days", "valid_purchase_count", "return_txn_count", "gross_monetary", "return_monetary", "net_monetary", "r_score", "f_score", "m_score", "rfm_code", "segment_code", "segment_name", "action_priority"},
    Expanded = Table.ExpandRecordColumn(Records, "features", OutputColumns),
    Sorted = Table.Sort(Expanded, {{"__customer", Order.Ascending}}),
    Selected = Table.SelectColumns(Sorted, OutputColumns),
    Typed = Table.TransformColumnTypes(Selected, {{"customer_key", type text}, {"as_of_date", type text}, {"currency", type text}, {"country", type text}, {"first_valid_purchase_date", type text}, {"last_valid_purchase_date", type text}, {"recency_days", Int64.Type}, {"valid_purchase_count", Int64.Type}, {"return_txn_count", Int64.Type}, {"gross_monetary", type number}, {"return_monetary", type number}, {"net_monetary", type number}, {"r_score", Int64.Type}, {"f_score", Int64.Type}, {"m_score", Int64.Type}, {"rfm_code", type text}, {"segment_code", type text}, {"segment_name", type text}, {"action_priority", type text}}, "en-US")
in
    Typed
