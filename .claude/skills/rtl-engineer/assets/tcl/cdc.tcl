# Fixed batch script of RTL activity 2 (rtl-coding/process.md §4.2, CDC): a Vivado project whose synth_1
# run is followed by the company CDC script, with the company CDC waivers and the module's check waivers
# sourced. The company scripts are read from the pinned checkout; nothing is copied here. No agent edits it.
#
# Usage: vivado -mode batch -nojournal -source cdc.tcl -tclargs <package_dir>
# run.env: TOP, PART, CDC_SCRIPT, CDC_WAIVERS (company), CHECK_WAIVERS (the module's, may be empty).
set pkg [file normalize [lindex $argv 0]]
set out [file join $pkg results]
file mkdir $out
array set cfg {CDC_WAIVERS "" CHECK_WAIVERS ""}
set fh [open [file join $pkg run.env]]
while {[gets $fh line] >= 0} {
  if {[regexp {^\s*([A-Z_]+)\s*=\s*(.*?)\s*$} $line -> k v]} { set cfg($k) $v }
}
close $fh
create_project -force cdc_proj [file join $pkg cdc_proj] -part $cfg(PART)
set fh [open [file join $pkg files.txt]]
while {[gets $fh f] >= 0} { set f [string trim $f]; if {$f ne ""} { add_files -norecurse $f } }
close $fh
add_files -fileset constrs_1 -norecurse [file join $pkg ooc.xdc]
set_property top $cfg(TOP) [current_fileset]
set_property -name {STEPS.SYNTH_DESIGN.ARGS.MORE OPTIONS} -value {-mode out_of_context} -objects [get_runs synth_1]
launch_runs synth_1 -jobs 4
wait_on_run synth_1
open_run synth_1
foreach w [list $cfg(CDC_WAIVERS) $cfg(CHECK_WAIVERS)] { if {$w ne "" && [file exists $w]} { source $w } }
# The company script reports and parses into the synth_1 run folder and raises "CDC CHECK FAILED" on an
# unwaived row; its tables are copied to results/ and read by rtl.py (the verdict is the parser's).
set rc [catch {source $cfg(CDC_SCRIPT)} msg]
set sd [get_property DIRECTORY [get_runs synth_1]]
foreach f {cdc_report_full.rpt cdc_report_full.csv cdc_report_filtered.txt} {
  if {[file exists [file join $sd $f]]} { file copy -force [file join $sd $f] [file join $out $f] }
}
puts "CDC DONE rc=$rc $msg"
