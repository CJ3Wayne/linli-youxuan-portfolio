// Refresh the Power BI Desktop local model from PostgreSQL.
//
// Invoked by scripts/refresh_powerbi.ps1 through Tabular Editor:
//   TabularEditor.exe -L "<pbix name>" -S refresh_model.csx
//
// The -L (LOCAL) switch connects to the Analysis Services instance hosted by
// the running Power BI Desktop, which is exactly the model the import-mode
// report reads from. Refresh must run against a live AS connection, so this
// script only works while Desktop has the report open.
//
// Per Tabular Editor docs, refresh is issued as a TMSL command through
// ExecuteCommand(), not via table.RequestRefresh().

var database = Model.Database.Name;
Output("开始刷新模型: " + database);

var sw = System.Diagnostics.Stopwatch.StartNew();

// "full" = reload all data from the source and recalculate.
var tmsl = "{ \"refresh\": { \"type\": \"full\", \"objects\": [ { \"database\": \"" + database + "\" } ] } }";
try
{
    ExecuteCommand(tmsl);
}
catch (Exception ex)
{
    // Without an explicit rethrow Tabular Editor can leave the caller with a
    // zero exit code, and the pipeline would record a refresh that never
    // happened. refresh_powerbi.py only writes "refreshed" when it also sees
    // the completion line below, so this must stay loud.
    Error("模型刷新失败: " + ex.Message);
    throw;
}

sw.Stop();
Output("刷新完成，耗时 " + sw.Elapsed.TotalSeconds.ToString("0.0") + " 秒");
