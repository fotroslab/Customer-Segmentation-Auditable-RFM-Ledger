let
    P = RFM_Parameters,
    All = RFM_Transactions_Classified,
    Valid = Table.SelectRows(All, each [__eligible]),
    Quarantine = Table.SelectRows(All, each not [__eligible]),
    GBP = Table.SelectRows(All, each [__currency] = P[Currency]),
    GBPBad = Table.SelectRows(Quarantine, each [__currency] = P[Currency]),
    Universe = Table.SelectRows(All, each [__universe]),
    Customers = RFM_CustomerFeatures,
    SafeSum = (values as list) as number => let nums = List.RemoveNulls(values) in if List.IsEmpty(nums) then 0 else List.Sum(nums),
    InputPence = SafeSum(GBP[__cents]), ValidPence = SafeSum(Valid[__cents]), ExceptionPence = SafeSum(GBPBad[__cents]),
    CustomerPence = Int64.From(Number.Round(SafeSum(Customers[net_monetary]) * 100, 0, RoundingMode.AwayFromZero)),
    Codes = {"SEG-01", "SEG-02", "SEG-03", "SEG-04", "SEG-05", "SEG-06", "SEG-07", "SEG-08"},
    Known = Table.SelectRows(Customers, each List.Contains(Codes, [segment_code])),
    SegmentPence = Int64.From(Number.Round(SafeSum(Known[net_monetary]) * 100, 0, RoundingMode.AwayFromZero)),
    Mk = (id as text, label as text, unit as text, ll as text, l as number, rl as text, r as number) as record =>
        let divisor = if unit = P[Currency] then 100 else 1
        in [check_id=id, check_name=label, unit=unit, lhs_label=ll, lhs_value=l/divisor, rhs_label=rl, rhs_value=r/divisor, variance=(l-r)/divisor, status=if l=r then "PASS" else "FAIL"],
    Checks = {
        Mk("REC-01", "Input rows vs eligible plus quarantined", "rows", "Input rows", Table.RowCount(All), "Eligible + exceptions", Table.RowCount(Valid)+Table.RowCount(Quarantine)),
        Mk("REC-02", "Reporting-currency parsed net conservation", P[Currency], "Input GBP parsed", InputPence, "Eligible + exceptions GBP parsed", ValidPence+ExceptionPence),
        Mk("REC-03", "Eligible transactions vs customer net", P[Currency], "Eligible GBP net", ValidPence, "Customer GBP net", CustomerPence),
        Mk("REC-04", "Customer net vs known segments", P[Currency], "Customer GBP net", CustomerPence, "Known segment GBP net", SegmentPence),
        Mk("REC-05", "Segmentation universe vs segment customers", "customers", "Distinct universe customers", List.Count(List.Distinct(Universe[__customer])), "Segment customer count", Table.RowCount(Known)),
        Mk("REC-06", "Non-reporting currency leakage", "rows", "Non-GBP eligible rows", Table.RowCount(Table.SelectRows(Valid, each [__currency] <> P[Currency])), "Target", 0),
        Mk("REC-07", "Future-date leakage", "rows", "Future eligible rows", Table.RowCount(Table.SelectRows(Valid, each [__date] > P[AsOf])), "Target", 0)
    },
    Output = Table.FromRecords(Checks, type table [check_id=text, check_name=text, unit=text, lhs_label=text, lhs_value=number, rhs_label=text, rhs_value=number, variance=number, status=text])
in
    Output
