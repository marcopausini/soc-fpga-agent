# Fixed batch script of RTL activity 2 (rtl-coding/process.md §4.2): out-of-context synthesis and
# implementation of one module, clocks constrained at 1.15 times the target frequency by the generated
# ooc.xdc. The same for every module; no agent writes or edits it (RTL §1). Origin: WI-018 trial run_ooc.tcl.
#
# Usage: vivado -mode batch -nojournal -source ooc.tcl -tclargs <package_dir>
# The package (written by rtl.py impl) holds: files.txt (one SystemVerilog path per line), ooc.xdc,
# run.env (KEY=VALUE: TOP, PART, IMPL, STALL_NET). Results in <package_dir>/results/.

set pkg [file normalize [lindex $argv 0]]
set out [file join $pkg results]
file mkdir $out
array set cfg {IMPL 1 STALL_NET ""}
set fh [open [file join $pkg run.env]]
while {[gets $fh line] >= 0} {
  if {[regexp {^\s*([A-Z_]+)\s*=\s*(.*?)\s*$} $line -> k v]} { set cfg($k) $v }
}
close $fh
foreach k {TOP PART} { if {![info exists cfg($k)]} { error "run.env: $k missing" } }

set fh [open [file join $pkg files.txt]]
while {[gets $fh f] >= 0} {
  set f [string trim $f]
  if {$f ne ""} { read_verilog -sv $f }
}
close $fh
read_xdc -mode out_of_context [file join $pkg ooc.xdc]

proc count {filter} { return [llength [get_cells -hier -quiet -filter $filter]] }

proc report_stage {stage out stall} {
  report_utilization -file [file join $out utilization_$stage.rpt]
  report_timing_summary -max_paths 10 -file [file join $out timing_summary_$stage.rpt]
  report_methodology -file [file join $out methodology_$stage.rpt]
  report_clock_interaction -file [file join $out clock_interaction_$stage.rpt]
  set fh [open [file join $out paths_$stage.csv] w]
  puts $fh "slack_ns,logic_levels,startpoint,endpoint"
  foreach p [get_timing_paths -setup -max_paths 100000 -nworst 1 -unique_pins] {
    puts $fh [format "%s,%s,%s,%s" [get_property SLACK $p] [get_property LOGIC_LEVELS $p] \
      [get_property STARTPOINT_PIN $p] [get_property ENDPOINT_PIN $p]]
  }
  close $fh
  set wns [get_property SLACK [get_timing_paths -setup -max_paths 1 -nworst 1]]
  set whs [get_property SLACK [get_timing_paths -hold -max_paths 1 -nworst 1]]
  set fan null
  if {$stall ne ""} {
    set n [get_nets -quiet -hier $stall]
    if {[llength $n]} { set fan [get_property FLAT_PIN_COUNT [lindex $n 0]] }
  }
  set fh [open [file join $out summary_$stage.json] w]
  puts $fh "{\"stage\": \"$stage\", \"wns_ns\": [expr {$wns eq "" ? "null" : $wns}], \"whs_ns\": [expr {$whs eq "" ? "null" : $whs}],"
  puts $fh " \"lut\": [count {PRIMITIVE_GROUP == LUT}], \"ff\": [count {PRIMITIVE_GROUP == FLOP_LATCH}],"
  puts $fh " \"dsp\": [count {PRIMITIVE_GROUP == ARITHMETIC && REF_NAME =~ DSP*}], \"bram\": [count {PRIMITIVE_GROUP == BLOCKRAM}],"
  puts $fh " \"latches\": [count {PRIMITIVE_TYPE =~ REGISTER.LATCH.*}], \"stall_fanout\": $fan,"
  puts $fh " \"vivado\": \"[version -short]\"}"
  close $fh
}

synth_design -top $cfg(TOP) -part $cfg(PART) -mode out_of_context
report_stage synth $out $cfg(STALL_NET)
if {$cfg(IMPL)} {
  opt_design
  place_design
  phys_opt_design
  route_design
  report_stage routed $out $cfg(STALL_NET)
}
puts "OOC DONE $out"
