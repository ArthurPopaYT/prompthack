# 3-minute demo rehearsal timer. Run in a terminal next to the browser:
#   powershell -ExecutionPolicy Bypass -File scripts\demo_timer.ps1
# Press Enter each time you FINISH a section. At the end it prints your lap times against the targets
# (copy that block back into the chat for feedback). Runs 3 rounds by default.
param([int]$Rounds = 3)

$sections = @(
    @{ Name = 'Hook';           Target = 20 },
    @{ Name = 'Story (VGR IVF)'; Target = 80 },
    @{ Name = 'Proof';          Target = 115 },
    @{ Name = 'Rules tiers';    Target = 145 },
    @{ Name = 'Scale + Maritime'; Target = 170 },
    @{ Name = 'Close';          Target = 180 }
)
$all = @()
foreach ($round in 1..$Rounds) {
    Write-Host "`n=== Round $round of $Rounds ===" -ForegroundColor Cyan
    Read-Host 'Press Enter to START the clock'
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $laps = @()
    foreach ($s in $sections) {
        Write-Host ("  now: {0,-18} (finish by {1}:{2:D2})" -f $s.Name, [int][math]::Floor($s.Target / 60), $s.Target % 60) -NoNewline
        [void](Read-Host ' ')
        $at = [math]::Round($sw.Elapsed.TotalSeconds, 1)
        $delta = [math]::Round($at - $s.Target, 1)
        $color = if ($delta -le 0) { 'Green' } elseif ($delta -le 10) { 'Yellow' } else { 'Red' }
        Write-Host ("    done at {0,6}s  ({1:+0.0;-0.0}s vs target)" -f $at, $delta) -ForegroundColor $color
        $laps += [pscustomobject]@{ Round = $round; Section = $s.Name; DoneAt = $at; Target = $s.Target; Delta = $delta }
    }
    $all += $laps
}
Write-Host "`n--- copy this into the chat ---"
$all | Format-Table Round, Section, DoneAt, Target, Delta -AutoSize | Out-String -Width 120 | Write-Host
