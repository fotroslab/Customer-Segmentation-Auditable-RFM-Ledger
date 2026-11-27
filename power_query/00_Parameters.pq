let
    Config = Excel.CurrentWorkbook(){[Name="tblConfig"]}[Content],
    GetValue = (key as text) as text =>
        let matches = Table.SelectRows(Config, each [parameter] = key)
        in if Table.RowCount(matches) <> 1 then error "Each configuration parameter must occur exactly once: " & key
           else Text.Trim(Text.From(matches{0}[value], "en-US")),
    Path = GetValue("source_path"),
    AsOfText = GetValue("as_of_date"),
    AsOf = try Date.FromText(AsOfText, [Format="yyyy-MM-dd", Culture="en-US"]) otherwise null,
    Currency = Text.Upper(GetValue("reporting_currency")),
    CheckedPath = if Path = "" or Text.StartsWith(Path, "ENTER_") then error "Set source_path to an absolute local CSV path in Inputs_Config." else Path,
    CheckedDate = if AsOf = null then error "as_of_date must be YYYY-MM-DD." else if Date.ToText(AsOf, [Format="yyyy-MM-dd", Culture="en-US"]) <> AsOfText then error "as_of_date must be YYYY-MM-DD." else AsOf,
    CheckedCurrency = if Currency <> "GBP" then error "This rule set uses GBP monetary thresholds; currency must be GBP." else Currency
in
    [FilePath=CheckedPath, AsOf=CheckedDate, Currency=CheckedCurrency]
