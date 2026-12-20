# Fixed JasperGold script of RTL activity 2 (rtl-coding/process.md §4.2, Formal): prove every property of
# the frozen properties file bound to the module, with each cover reached. Origin: WI-018 trial run_jg.tcl.
# No agent edits it.
#
# Usage, from the package folder: jg -batch -tcl jg.tcl
# Environment: JG_FILES (file listing the RTL and properties paths, one per line), JG_TOP, JG_CLOCKS (space
# separated clock ports), JG_RESET (reset expression, e.g. "dsp_rst || pl_rst"), JG_TIME (seconds).
set files {}
set fh [open $env(JG_FILES)]
while {[gets $fh f] >= 0} { set f [string trim $f]; if {$f ne ""} { lappend files $f } }
close $fh
file mkdir results
clear -all
analyze -sv12 {*}$files
elaborate -top $env(JG_TOP)
foreach c $env(JG_CLOCKS) { clock $c }
reset -expression $env(JG_RESET)
set_prove_time_limit $env(JG_TIME)s
prove -all
set fh [open results/jg.csv w]
puts $fh "property,type,status"
foreach p [get_property_list -include {type {assert cover}}] {
  puts $fh "$p,[get_property_info $p -list type],[get_status $p]"
}
close $fh
catch { report -summary -force -result -file results/jg_summary.txt }
exit
