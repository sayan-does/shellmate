# ShellMate PowerShell Adapter - PSReadLine two-phase annotations
# Install: add to $PROFILE ->  . <path-to>/adapters/powershell_adapter.ps1
# Encoding: ASCII-safe strings for Windows PowerShell 5.1 compatibility

$script:ShellMateRoot = Split-Path -Parent $PSScriptRoot
if (-not $script:ShellMateRoot) {
    $script:ShellMateRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
    $script:ShellMateRoot = Split-Path -Parent $script:ShellMateRoot
}

$script:SMTimer = $null
$script:ShellMateLastDangerous = $null
$script:ShellMateNeedsConfirm = $null
$script:ShellMatePython = $null
$script:SMConsequenceShown = $null       # command for which consequence was shown
$script:SMConsequenceRequireConfirm = $null  # command needing second Enter
$script:SMConsequenceConfirmArmed = $null    # set after first Enter blocked
$script:SMConsequenceJob = $null         # background job fetching consequence

function Get-ShellMatePython {
    if ($script:ShellMatePython) { return $script:ShellMatePython }
    $candidates = @("python", "python3", "py")
    foreach ($c in $candidates) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) {
            $script:ShellMatePython = $cmd.Source
            return $script:ShellMatePython
        }
    }
    return $null
}

# B8: rule/AI text may contain emoji. A Windows console on an OEM code page cannot encode
# them and prints "??", so reduce display text to printable ASCII (and tidy the gaps).
function ConvertTo-ShellMateDisplayText {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return "" }
    $t = [regex]::Replace($Text, '[^ -~]+', ' ')
    return ([regex]::Replace($t, '\s{2,}', ' ')).Trim()
}

function Show-ShellMateAnnotation {
    param(
        [string]$Text,
        [string]$Severity = "MEDIUM"
    )
    $Text = ConvertTo-ShellMateDisplayText $Text
    if ([string]::IsNullOrWhiteSpace($Text)) { return }

    $ESC = [char]27
    $color = switch ($Severity) {
        "CRITICAL" { "${ESC}[91m" }
        "HIGH" { "${ESC}[91m" }
        "blocking" { "${ESC}[91m" }
        default { "${ESC}[93m" }
    }
    $reset = "${ESC}[0m"

    # Fallback for legacy consoles without VT
    if (-not $env:TERM -and $PSVersionTable.PSVersion.Major -le 5) {
        Write-Host ""
        Write-Host $Text -ForegroundColor Red
        return
    }

    # Save cursor, move down 1, clear line, write, restore - target <2ms
    [Console]::Write("${ESC}[s${ESC}[1B${ESC}[2K${color}${Text}${reset}${ESC}[u")
}

# Terminal width for the daemon/matcher to lay the preview out (they wrap; we only print).
function Get-ShellMateWidth {
    try { $w = [int]$Host.UI.RawUI.WindowSize.Width; if ($w -ge 30) { return $w } } catch {}
    return 80
}

$script:SMPreviewRows = 0   # rows drawn below the prompt by the last preview

# Draw preview lines (each {text, role}; layout already done in Python) UNDER the prompt.
# Roles map to colours: caution=red, warning=yellow, suggestion=green, dim=grey.
# One save (ESC 7), relative moves for every row, one restore (ESC 8). IND (ESC D) first, so a
# prompt on the last screen row scrolls instead of being overwritten. Each row starts at
# column 1 (the cursor is at the end of what the user typed).
function Show-ShellMatePreview {
    param($Lines)
    $rows = @($Lines | Where-Object { $_ -and $_.text })
    if ($rows.Count -eq 0) { return }
    $ESC = [char]27
    $sgr = @{ caution = "91"; warning = "93"; suggestion = "92"; dim = "90" }
    $n = $rows.Count
    $script:SMPreviewRows = [Math]::Max($script:SMPreviewRows, $n)

    $buf = New-Object System.Text.StringBuilder
    [void]$buf.Append(("${ESC}D" * $n))          # make room (scrolls if needed)
    [void]$buf.Append("${ESC}[${n}A")            # back to the prompt row
    [void]$buf.Append("${ESC}7")                 # remember the cursor
    foreach ($r in $rows) {
        $text = [regex]::Replace([string]$r.text, '[^ -~]', '')   # ASCII only; keep the indent
        $c = $sgr[[string]$r.role]; if (-not $c) { $c = "0" }
        [void]$buf.Append("${ESC}[1B${ESC}[1G${ESC}[2K${ESC}[${c}m${text}${ESC}[0m")
    }
    [void]$buf.Append("${ESC}8")                 # cursor back where the user is typing
    [Console]::Write($buf.ToString())
}

function Clear-ShellMatePreview {
    if ($script:SMPreviewRows -le 0) { return }
    $ESC = [char]27
    $buf = New-Object System.Text.StringBuilder
    [void]$buf.Append("${ESC}7")
    for ($i = 1; $i -le $script:SMPreviewRows; $i++) { [void]$buf.Append("${ESC}[1B${ESC}[1G${ESC}[2K") }
    [void]$buf.Append("${ESC}8")
    [Console]::Write($buf.ToString())
    $script:SMPreviewRows = 0
}

# Kept under the old name: other code (and users' scripts) call it.
function Clear-ShellMateConsequence { Clear-ShellMatePreview }

function Invoke-ShellMateConsequenceAsync {
    param([string]$Command)

    # Show a quiet placeholder immediately (cleared when the answer arrives)
    Clear-ShellMatePreview
    Show-ShellMatePreview @(@{ text = "  Checking..."; role = "dim" })

    # Stop any previous consequence job
    if ($script:SMConsequenceJob) {
        Stop-Job $script:SMConsequenceJob -ErrorAction SilentlyContinue
        Remove-Job $script:SMConsequenceJob -Force -ErrorAction SilentlyContinue
        $script:SMConsequenceJob = $null
    }

    $py = Get-ShellMatePython
    $client = Get-ShellMateClientPath
    $capturedCmd = $Command
    $capturedWidth = Get-ShellMateWidth

    $script:SMConsequenceJob = Start-Job -ScriptBlock {
        param($py, $client, $cmd, $w)
        try {
            $raw = & $py $client $cmd --width $w 2>$null | Out-String
            if ($raw) { return ($raw | ConvertFrom-Json) }
        } catch {}
        return $null
    } -ArgumentList $py, $client, $capturedCmd, $capturedWidth
}

function Invoke-ShellMateInstantCheck {
    param([string]$Command)
    $py = Get-ShellMatePython
    if (-not $py) { return $null }

    $matcher = Join-Path $script:ShellMateRoot "rules\catastrophic_matcher.py"
    if (-not (Test-Path $matcher)) {
        $matcher = Join-Path $PSScriptRoot "..\rules\catastrophic_matcher.py"
    }

    try {
        $json = & $py $matcher $Command --width (Get-ShellMateWidth) 2>$null | Out-String
        if ($json) {
            return ($json | ConvertFrom-Json)
        }
    } catch {}
    return $null
}

function Start-ShellMateDebounce {
    param([string]$Command)

    if ($script:SMTimer) {
        $script:SMTimer.Stop()
        $script:SMTimer.Dispose()
        $script:SMTimer = $null
    }

    $py = Get-ShellMatePython
    if (-not $py) { return }

    $client = Join-Path $script:ShellMateRoot "ipc\ps_client.py"
    if (-not (Test-Path $client)) {
        $client = Join-Path $PSScriptRoot "..\ipc\ps_client.py"
    }

    $script:SMTimer = [System.Timers.Timer]::new(300)
    $script:SMTimer.AutoReset = $false
    $capturedCmd = $Command
    $capturedPy = $py
    $capturedClient = $client
    $capturedWidth = Get-ShellMateWidth
    $script:SMTimer.add_Elapsed({
        try {
            $raw = & $capturedPy $capturedClient $capturedCmd --width $capturedWidth 2>$null | Out-String
            if ($raw) {
                $result = $raw | ConvertFrom-Json
                $lines = @($result.preview_lines)
                if ($lines.Count -gt 0) { Show-ShellMatePreview $lines }
            }
        } catch {}
    }.GetNewClosure())
    $script:SMTimer.Start()
}

function Stop-ShellMateDebounce {
    if ($script:SMTimer) {
        $script:SMTimer.Stop()
        $script:SMTimer.Dispose()
        $script:SMTimer = $null
    }
}

# Enter key interception - Tier 1 instant block, Tier 2 accept + debounce
try {
    Set-PSReadLineKeyHandler -Key Enter -ScriptBlock {
        param($key, $arg)

        $command = $null
        $cursor = $null
        [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$command, [ref]$cursor)

        if ([string]::IsNullOrWhiteSpace($command)) {
            [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
            return
        }

        # Tier 1: Instant catastrophic check
        $instant = Invoke-ShellMateInstantCheck -Command $command
        if ($instant -and $instant.matched) {
            # Double-tap confirm: first Enter blocks (and explains), second allows
            if ($script:ShellMateLastDangerous -ne $command) {
                $lines = @($instant.preview_lines)
                if ($lines.Count -gt 0) {
                    Show-ShellMatePreview $lines
                } else {
                    $msg = if ($instant.message) { $instant.message } else { "dangerous command" }
                    Show-ShellMateAnnotation -Text ("[STOP] " + $msg) -Severity blocking
                }
                $script:ShellMateLastDangerous = $command
                $script:ShellMateNeedsConfirm = $command
                return  # Suppress Enter
            }
            # Second Enter - allow through
            $script:ShellMateLastDangerous = $null
            $script:ShellMateNeedsConfirm = $null
        }

        Stop-ShellMateDebounce

        # Consequence gate: HIGH/CRITICAL commands need second Enter after preview
        if ($script:SMConsequenceRequireConfirm -and $script:SMConsequenceRequireConfirm -eq $command) {
            if ($script:SMConsequenceConfirmArmed -ne $command) {
                $script:SMConsequenceConfirmArmed = $command
                Show-ShellMateAnnotation -Text "Press Enter again only if you are sure." -Severity blocking
                return  # Suppress first Enter
            }
            $script:SMConsequenceRequireConfirm = $null
            $script:SMConsequenceConfirmArmed = $null
            # Second Enter — allow execution
        } else {
            $script:SMConsequenceConfirmArmed = $null
        }
        Clear-ShellMateConsequence
        $script:SMConsequenceShown = $null

        Start-ShellMateDebounce $command
        [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
    }
} catch {
    Write-Verbose "ShellMate: PSReadLine Enter hook unavailable: $_"
}

# Also expose analysis helper for non-PSReadLine hosts
function Invoke-ShellMateAnalysis {
    param([string]$Command)
    if ([string]::IsNullOrWhiteSpace($Command)) { return }

    $instant = Invoke-ShellMateInstantCheck -Command $Command
    if ($instant -and $instant.matched) {
        Show-ShellMateAnnotation -Text ("[!] BLOCKING - " + $instant.message) -Severity blocking
        return
    }

    $py = Get-ShellMatePython
    $client = Join-Path $script:ShellMateRoot "ipc\ps_client.py"
    if ($py -and (Test-Path $client)) {
        try {
            $raw = & $py $client $Command 2>$null | Out-String
            $result = $raw | ConvertFrom-Json
            if ($result.annotation) {
                Show-ShellMateAnnotation -Text $result.annotation -Severity $result.severity
            }
        } catch {}
    }
}

function Get-ShellMateClientPath {
    $client = Join-Path $script:ShellMateRoot "ipc\ps_client.py"
    if (-not (Test-Path $client)) {
        $client = Join-Path $PSScriptRoot "..\ipc\ps_client.py"
    }
    return $client
}

function Invoke-ShellMateComplete {
    param([string]$Prefix)
    $py = Get-ShellMatePython
    $client = Get-ShellMateClientPath
    if (-not $py -or -not (Test-Path $client)) { return @() }
    try {
        $raw = & $py $client "--complete" $Prefix 2>$null | Out-String
        if (-not $raw) { return @() }
        $result = $raw | ConvertFrom-Json
        if ($result.completions) { return @($result.completions) }
    } catch {}
    return @()
}

# --- Step 3.5: Ghost text (PS 7.2+ predictor) or Tab fallback (PS 5.1) ---
$script:ShellMatePredictorRegistered = $false
$script:SMLastSuggestion = $null
$script:SMLastPrefix = $null

$psrl = Get-Module PSReadLine -ErrorAction SilentlyContinue
$canPredict = (
    $PSVersionTable.PSVersion -ge [Version]"7.2" -and
    $null -ne $psrl -and
    $psrl.Version -ge [Version]"2.1"
)

# DISABLED (B3/B13): a *script* class predictor is invoked by PSReadLine on background
# threads at every keystroke. That runs script in the same runspace the Enter handler
# needs and corrupts it: with the predictor loaded, Enter throws "An exception occurred
# in custom key handler ... 'Invoke-ShellMateInstantCheck' is not recognized" and no
# command is ever submitted (proven by bisecting: predictor off = no errors, on = errors).
# Ghost text needs a compiled (Add-Type C#) predictor that only reads an in-memory cache;
# until then the Tab handler below is the suggestion path. Set SM_UNSAFE_SCRIPT_PREDICTOR=1
# to re-enable the old behaviour for debugging only.
if ($canPredict -and $env:SM_UNSAFE_SCRIPT_PREDICTOR -eq "1") {
    $predictorFile = Join-Path $PSScriptRoot "powershell_predictor.ps1"
    if (Test-Path $predictorFile) {
        # Guard against predictor load/compile failures (e.g. prediction-API
        # drift across PS builds) so the adapter still loads and the Tab
        # ghost-text fallback below can engage instead of spewing errors.
        try { . $predictorFile } catch { Write-Verbose "ShellMate: predictor load failed: $_" }
    }
}

# --- Tab: opt-in only ---------------------------------------------------------
# Setting `ui.tab_autocomplete` (config.yaml, default OFF; `sm config set tab on|off`).
# OFF -> Tab is exactly the user's own completion. ON -> Tab accepts a ShellMate
# suggestion, and falls back to the user's own completion when there is none.
# The setting is re-read on every Tab press, so changing it needs no new shell.
$global:SMOrigTabFunction = "TabCompleteNext"
try {
    $smBound = Get-PSReadLineKeyHandler -Bound | Where-Object { $_.Key -eq "Tab" } | Select-Object -First 1
    if ($smBound -and $smBound.Function -and
        [Microsoft.PowerShell.PSConsoleReadLine].GetMethod([string]$smBound.Function)) {
        $global:SMOrigTabFunction = [string]$smBound.Function   # e.g. MenuComplete if the user chose it
    }
} catch {}

function Get-ShellMateTabSetting {
    try {
        $dir = if ($env:APPDATA) { Join-Path $env:APPDATA "ShellMate" }
               elseif ($env:XDG_CONFIG_HOME) { Join-Path $env:XDG_CONFIG_HOME "shellmate" }
               else { Join-Path $HOME ".config/shellmate" }
        $f = Join-Path $dir "config.yaml"
        if (-not (Test-Path $f)) { return $false }
        return [bool](Select-String -Path $f -Pattern '^\s*tab_autocomplete:\s*true\s*$' -Quiet)
    } catch { return $false }
}

function Invoke-ShellMateNativeTab {
    $fn = $global:SMOrigTabFunction
    [Microsoft.PowerShell.PSConsoleReadLine]::$fn()
}

# Path B: Tab handler (the only suggestion path while the ghost-text predictor is disabled)
if (-not $script:ShellMatePredictorRegistered) {
    try {
        Set-PSReadLineKeyHandler -Key Tab -ScriptBlock {
            param($key, $arg)
            if (-not (Get-ShellMateTabSetting)) {
                Invoke-ShellMateNativeTab   # opt-in feature is off: not ours to touch
                return
            }
            $line = $null; $cursor = $null
            [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line, [ref]$cursor)
            if ($null -eq $line) { $line = "" }
            $prefix = if ($cursor -gt 0 -and $cursor -le $line.Length) { $line.Substring(0, $cursor) } else { $line }

            # Second Tab: suggestion cached → accept + show consequence
            if ($script:SMLastPrefix -eq $prefix -and $script:SMLastSuggestion) {
                $accepted = $script:SMLastSuggestion
                [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $line.Length, $accepted)
                $script:SMLastSuggestion = $null
                $script:SMLastPrefix = $null
                $script:SMConsequenceShown = $accepted

                # Fetch consequence in background
                Invoke-ShellMateConsequenceAsync -Command $accepted

                # Poll job for up to 1.5s then render
                $deadline = [DateTime]::Now.AddSeconds(1.5)
                while ([DateTime]::Now -lt $deadline) {
                    Start-Sleep -Milliseconds 80
                    if ($script:SMConsequenceJob -and $script:SMConsequenceJob.State -ne 'Running') {
                        $result = Receive-Job $script:SMConsequenceJob -ErrorAction SilentlyContinue
                        Remove-Job $script:SMConsequenceJob -Force -ErrorAction SilentlyContinue
                        $script:SMConsequenceJob = $null
                        $lines = if ($result) { @($result.preview_lines) } else { @() }
                        Clear-ShellMatePreview                      # drop the "Checking..." placeholder
                        if ($lines.Count -gt 0) {
                            Show-ShellMatePreview $lines
                            # a [STOP] preview (red) needs an explicit second Enter
                            if ($lines[0].role -eq "caution") {
                                $script:SMConsequenceRequireConfirm = $accepted
                            }
                        }
                        break
                    }
                }
                return
            }

            # First Tab: get completions, show ghost text
            $script:SMLastSuggestion = $null
            $script:SMLastPrefix = $null
            try {
                $completions = @(Invoke-ShellMateComplete -Prefix $prefix)
                $suggestion = $completions | Select-Object -First 1
                if ($suggestion -and $suggestion -ne $prefix) {
                    $script:SMLastSuggestion = [string]$suggestion
                    $script:SMLastPrefix = $prefix
                    $ESC = [char]27
                    $suffix = ([string]$suggestion).Substring([Math]::Min($prefix.Length, ([string]$suggestion).Length))
                    if ($suffix) {
                        # Autocomplete ghost-text is a suggestion -> green (92),
                        # matching shellmate/ui/colors.py.
                        [Console]::Write("${ESC}[92m${suffix}${ESC}[0m")
                        [Console]::Write("${ESC}[$($suffix.Length)D")
                    }
                    return
                }
            } catch {}
            Invoke-ShellMateNativeTab   # no ShellMate suggestion: the user's own completion
        }
    } catch {
        Write-Verbose "ShellMate: Tab ghost-text handler unavailable: $_"
    }
}

# --- Step 3.6: Native argument completer (optional augment) ---
# Requires -CommandName; bare -Native prompts interactively in PS and hangs sourcing.
# Tab handler + predictor already cover ShellMate completions — skip global native
# registration unless a curated command list is provided via env.
$smNativeCmds = $env:SM_NATIVE_COMPLETERS
if ($smNativeCmds) {
    $names = @($smNativeCmds -split '[,; ]+' | Where-Object { $_ })
    if ($names.Count -gt 0) {
        try {
            Register-ArgumentCompleter -Native -CommandName $names -ScriptBlock {
                param(
                    [string]$wordToComplete,
                    [System.Management.Automation.Language.CommandAst]$commandAst,
                    [int]$cursorPosition
                )

                $fullLine = $commandAst.Extent.Text
                try {
                    $completions = @(Invoke-ShellMateComplete -Prefix $fullLine)
                    foreach ($c in $completions) {
                        [System.Management.Automation.CompletionResult]::new(
                            [string]$c,
                            [string]$c,
                            "ParameterValue",
                            ("ShellMate: " + [string]$c)
                        )
                    }
                } catch {}
            }
        } catch {
            Write-Verbose "ShellMate: ArgumentCompleter registration unavailable: $_"
        }
    }
}
