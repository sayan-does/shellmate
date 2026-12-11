# ShellMate inline suggestions ("ghost text") for PS 7.2+ / PSReadLine 2.1+.
# Sourced only when those version checks pass, so powershell_adapter.ps1 stays parseable on 5.1.
#
# WHY THIS IS COMPILED C#, NOT A POWERSHELL CLASS: PSReadLine calls a predictor on a
# background thread at every keystroke. A *script* class runs PowerShell on that thread, in
# the same runspace the Enter key handler needs, and corrupts it (Enter then throws "An
# exception occurred in custom key handler ... not recognized" and no command is ever
# submitted). A compiled class touches no PowerShell state: it only reads the static
# tables below, so it answers in microseconds and cannot interfere with anything.
#
# The tables and the algorithm mirror _local_completions() in shellmate/ipc/ps_client.py
# (a test keeps them identical). Every suggestion is a FULL line that extends what was typed.

$script:SMPredictorSource = @'
using System;
using System.Collections.Generic;
using System.Management.Automation;
using System.Management.Automation.Subsystem;
using System.Management.Automation.Subsystem.Prediction;
using System.Threading;

namespace ShellMate
{
    public sealed class Predictor : ICommandPredictor
    {
        public Guid Id { get { return new Guid("d8f1b5a2-4c3e-4f7d-9a8b-1e2f3c4d5e6f"); } }
        public string Name { get { return "ShellMate"; } }
        public string Description { get { return "Safe, plain-English command suggestions"; } }

        static readonly Dictionary<string, string[]> Sub = new Dictionary<string, string[]>
        {
            { "git", new[] { "status", "push", "pull", "commit", "checkout", "branch", "log", "diff",
                             "add", "merge", "rebase", "reset", "fetch", "clone", "stash", "remote" } },
            { "docker", new[] { "ps", "images", "run", "build", "exec", "stop", "rm", "compose", "logs" } },
            { "kubectl", new[] { "get", "apply", "delete", "describe", "logs", "exec", "port-forward" } },
            { "npm", new[] { "install", "run", "test", "build", "start", "ci" } },
        };

        static readonly Dictionary<string, string[]> Flags = new Dictionary<string, string[]>
        {
            { "git", new[] { "--force", "--all", "--verbose", "--help", "--amend", "--no-verify" } },
            { "docker", new[] { "--help", "--version", "--verbose", "--rm", "-it" } },
            { "kubectl", new[] { "--namespace", "--context", "--kubeconfig", "--help" } },
        };

        // Public so a test can compare it with the Python implementation.
        public static List<string> Complete(string input)
        {
            var result = new List<string>();
            string partial = (input ?? "").Trim();
            if (partial.Length == 0 || partial.IndexOf('"') >= 0 || partial.IndexOf('\'') >= 0) return result;

            string[] tokens = partial.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
            if (tokens.Length < 2) return result;        // still typing the program name: leave it to the shell

            string program = tokens[0].ToLowerInvariant();
            string current = tokens[tokens.Length - 1];
            string typedBase = partial.Substring(0, partial.Length - current.Length);

            if (current.StartsWith("-"))
            {
                string[] flags;
                if (Flags.TryGetValue(program, out flags))
                    foreach (string f in flags)
                        if (f.StartsWith(current, StringComparison.Ordinal) && f != current && result.Count < 5)
                            result.Add(typedBase + f);
                return result;
            }

            string[] subs;
            if (tokens.Length == 2 && Sub.TryGetValue(program, out subs))
                foreach (string s in subs)
                    if (s.StartsWith(current, StringComparison.Ordinal) && result.Count < 5)
                        result.Add(program + " " + s);
            return result;
        }

        public SuggestionPackage GetSuggestion(PredictionClient client, PredictionContext context, CancellationToken cancellationToken)
        {
            List<string> found = Complete(context.InputAst.Extent.Text);
            if (found.Count == 0) return default(SuggestionPackage);
            var list = new List<PredictiveSuggestion>();
            foreach (string s in found) list.Add(new PredictiveSuggestion(s));
            return new SuggestionPackage(list);
        }

        public bool CanAcceptFeedback(PredictionClient client, PredictorFeedbackKind feedback) { return false; }
        public void OnSuggestionDisplayed(PredictionClient client, uint session, int countOrIndex) { }
        public void OnSuggestionAccepted(PredictionClient client, uint session, string acceptedSuggestion) { }
        public void OnCommandLineAccepted(PredictionClient client, IReadOnlyList<string> history) { }
        public void OnCommandLineExecuted(PredictionClient client, string commandLine, bool success) { }
    }
}
'@

# Compile ONCE and cache the DLL (keyed by a hash of the source): compiling at every shell
# start cost ~0.9 s; loading the cached assembly is a few milliseconds.
function Import-ShellMatePredictorType {
    if ('ShellMate.Predictor' -as [type]) { return }
    $refs = @([System.Management.Automation.PSObject].Assembly.Location,
              "System.Collections", "System.Threading")
    $dll = $null
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $hash = ([System.BitConverter]::ToString($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($script:SMPredictorSource)))).Replace("-", "").Substring(0, 12)
        $base = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA "ShellMate\cache" }
                elseif ($env:XDG_CACHE_HOME) { Join-Path $env:XDG_CACHE_HOME "shellmate" }
                else { Join-Path $HOME ".cache/shellmate" }
        $dll = Join-Path $base "predictor-$hash.dll"
        if (-not (Test-Path $dll)) {
            New-Item -ItemType Directory -Force -Path $base | Out-Null
            $tmp = "$dll.$PID.tmp"
            Add-Type -TypeDefinition $script:SMPredictorSource -ReferencedAssemblies $refs -OutputAssembly $tmp -ErrorAction Stop
            Move-Item -Force -LiteralPath $tmp -Destination $dll   # atomic enough if two shells race
            # drop assemblies from older versions of this file (one still loaded by another shell is
            # locked on Windows; failing to delete it is fine)
            Get-ChildItem -LiteralPath $base -Filter "predictor-*.dll" -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -ne $dll } |
                Remove-Item -Force -ErrorAction SilentlyContinue
        }
        Add-Type -Path $dll -ErrorAction Stop
    } catch {
        # no cache possible (read-only profile, ...): compile in memory instead
        if (-not ('ShellMate.Predictor' -as [type])) {
            Add-Type -TypeDefinition $script:SMPredictorSource -ReferencedAssemblies $refs -ErrorAction Stop
        }
    }
}

$global:ShellMatePredictorRegistered = $false
try {
    Import-ShellMatePredictorType
    [System.Management.Automation.Subsystem.SubsystemManager]::RegisterSubsystem(
        [System.Management.Automation.Subsystem.SubsystemKind]::CommandPredictor,
        [ShellMate.Predictor]::new())
    $global:ShellMatePredictorRegistered = $true   # global: the Tab handler runs in another scope
} catch {
    Write-Verbose "ShellMate: predictor not registered: $_"
}

# Respect the user's own setting: keep history predictions, just ADD ours. (Forcing `Plugin`
# alone would silently turn their history suggestions off.) Separate from registration: this
# can refuse (e.g. output is redirected) without the predictor itself being unusable.
if ($global:ShellMatePredictorRegistered) {
    try {
        $smSource = (Get-PSReadLineOption).PredictionSource.ToString()
        if ($smSource -eq "None") {
            Set-PSReadLineOption -PredictionSource Plugin -ErrorAction Stop
        } elseif ($smSource -eq "History") {
            Set-PSReadLineOption -PredictionSource HistoryAndPlugin -ErrorAction Stop
        }
    } catch {
        Write-Verbose "ShellMate: could not enable plugin predictions: $_"
    }
}
