let raw=args();
let direct=raw.len==1 || starts_with(raw[1],"--");
fn arguments()->(const u8[:])[>..] {
    var result:(const u8[:])[>..]=[];
    if direct {
        let exact=raw.len==3 && raw[1]=="--exact";
        let filter=if exact {raw[2]} else {""};
        for item in ["goose-test","run",filter,"1","-1","1","","","","0","",""] {result.push(item);}
    } else {for item in raw {result.push(item);}}
    return result;
}
let a=arguments();
let retry_mode=a.len>=12 && a[9]=="1";
fn load_prior(retry:bool)->u8[>..] {
    var prior:u8[>..]=[];
    if a.len>=12 && a[10].len>0 && !read_file(a[10],prior) && retry {abort("missing history");}
    return prior;
}
let prior=load_prior(retry_mode);
struct Options {timed:bool,retry:bool,seed:i64,selected:i64,fast:bool,strict:bool,label:u8[],history:u8[]}
struct Result {id:i64,failed:bool,skipped:bool,pending:bool=false,partial:bool=false,cases:i64=0,assertions:i64=0,ns:i64=0,message:u8[]=[],rows:Row[]=[],verified:RetryCase[]=[],approvals:u8[]=""}
fn run_one(id:i64,opts:Options&) -> Result {
    let partial=opts.retry && opts.history.len>0 && find(opts.history,str("\n",key(id),"\n"))<0;
    var t=Test {timed:opts.timed,retry:if partial {opts.history[..]} else {""},row_filter:opts.label,fail_fast:opts.fast,strict:opts.strict,name:key(id),id:id,seed:opts.seed,selected:opts.selected};
    if opts.history.len>0 {
        let prefix=str(key(id),"[");
        for entry in split(opts.history,'\n') {
            if !starts_with(entry,prefix) || !ends_with(entry,"]") {continue;}
            let inside=entry[prefix.len..entry.len-1];
            if opts.retry {t.retries.insert(inside,true); t.retry_rows=true;}
            if starts_with(inside,"seed=") {
                let rest=inside[5..]; let comma=find(rest,",case=");
                if comma>0 {
                    let seed,seed_ok=parse_int(rest[..comma]);
                    let index,index_ok=parse_int(rest[comma+6..]);
                    if seed_ok && index_ok && seed>=0 && index>=0 {t.prior.push(RetryCase {seed,index});}
                }
            }
        }
    }
    let start=clock_ns();
    var message=execute(t) {invoke(id,t);};
    let ns=clock_ns()-start;
    gt_apply_policy(t,message);
    if (!t.incomplete || (t.in_generated && t.callbacks==0)) && t.iteration>=0 && message.len>0 {
        let index=t.iteration;
        let row_ns=if t.timed {clock_ns()-t.case_start} else {0};
        if t.pending_outcome {
            t.rows.push(Row {id:RowId.Named {id:generated_label(t.seed,index),label:generated_label(t.seed,index)},outcome:Outcome.Pending {message:copy(message)},ns:row_ns});
        } else if t.skipped {
            t.rows.push(Row {id:RowId.Named {id:generated_label(t.seed,index),label:generated_label(t.seed,index)},outcome:Outcome.Skip {message:copy(message)},ns:row_ns});
            t.skipped=false;
        } else {
            t.rows.push(Row {id:RowId.Named {id:generated_label(t.seed,index),label:generated_label(t.seed,index)},outcome:Outcome.Fail {message:copy(message)},ns:row_ns});
            t.failed=true;
            if t.selected<0 && t.retry.len==0 {
                for retry in t.prior {
                    if retry.seed==t.seed && retry.index>=0 && retry.index<index {t.verified.push(RetryCase {retry.seed,retry.index});}
                }
            }
        }
        t.incomplete=false; t.iteration=-1; t.current_label=""; message.clear();
    }
    if t.strict && message.len==0 && t.assertions==0 && t.rows.len==0 && t.verified.len==0 {
        return Result {id:id,failed:true,skipped:false,pending:false,partial:partial,cases:t.checks,assertions:t.assertions,ns:ns,message:"no assertions",rows:copy(t.rows),verified:copy(t.verified),approvals:copy(t.approvals)};
    }
    return Result {id:id,failed:t.failed || (message.len!=0 && !t.skipped && !t.pending_outcome),skipped:t.skipped,pending:t.pending_outcome,partial:partial,cases:t.checks,assertions:t.assertions,ns:ns,message:diagnostic(message),rows:copy(t.rows),verified:copy(t.verified),approvals:copy(t.approvals)};
}
fn number(s:u8[:])->i64 {
    let n,ok=parse_int(s);
    if !ok {abort("bad runner argument");} return n;
}
fn key(id:i64)->const u8[:] {
    let full=name(id);
    return full[..find(full," (")];
}
fn enabled(flag:u8[:])->bool {return find(a[11],flag)>=0;}
fn ::main(){goose_test_runner::start_suite();}
fn start_suite(){

    if direct && raw.len>1 {
        let machine=raw.len==4 && raw[2]=="--format" && raw[3]=="json";
        if raw[1]=="--list" && (raw.len==2 || machine) {
            var manifest=str("{\"version\":1,\"tests\":[");
            for i in total_tests {
                if !machine {print(key(i));continue;}
                if i>0 {manifest.push(',');}
                manifest.append("{\"name\":");json::format_string(manifest,key(i));
                manifest.append(",\"source\":");json::format_string(manifest,name(i));manifest.push('}');
            }
            if machine {print(manifest,"]}");}
            return;
        }
        if raw.len!=3 || raw[1]!="--exact" || find(raw[2],"::")<1 {abort("expected --list [--format json] or --exact suite::test");}
    }
    if a.len<12 {abort("use goose-test");}
    var label:u8[>..]=[];
    if !env("GT_LABEL",label) {label.clear();}
    let tag=if label.len>0 {str("[",label,"] ")} else {str("")};
    var suite_name:u8[>..]=[];
    if !env("GOOSE_TEST_SUITE",suite_name) {suite_name.clear();}
    var suite_xml:u8[>..]=[];
    xml(suite_xml,suite_name);
    let rows_mode=a[1]=="list" && enabled("--rows");
    var ids:i64[>..]=[];
    let bracket=find(a[2],"["); let case_filter=a[2].len-1;
    if bracket>=0 && (!ends_with(a[2],"]") || bracket+2>=a[2].len) {abort("invalid case filter");}
    let pattern=if bracket<0 {a[2]} else {a[2][..bracket]};
    for i in total_tests {
        if find(pattern,"::")>=0 {if key(i)!=pattern {continue;}}
        else if pattern.len>0 && find(key(i),pattern)<0 {continue;}
        if retry_mode && find(prior,str("\n",key(i),"\n"))<0 && find(prior,str("\n",key(i),"["))<0 {continue;}
        ids.push(i);
        if a[1]=="list" && !rows_mode {print(name(i));}
    }
    if ids.len==0 {abort("no matching tests");}
    if a[1]=="list" && !rows_mode {return;}
    var results:Result[>..]=[];
    var pending=copy(ids);
    let jobs=number(a[5]);
    let path=str(a[8],".durations");
    var durations=[0;total_tests];
    var saved:u8[>..]=[];
    if jobs>1 && !enabled("--fail-fast") && read_file(path,saved) {
        for row in split(saved,'\n') {
            let index,time,found=split_once(row,' ');
            if !found {continue;}
            let i,ok=parse_int(index);let ns,valid=parse_int(time);
            if ok && valid && i>=0 && i<total_tests {durations[i]=ns;}
        }
        sort(pending) {x,y=> durations[x]>durations[y] || (durations[x]==durations[y] && x<y)};
    }
    let opts=Options {enabled("--timings") || enabled("--verbose") || a[6].len>0 || a[7].len>0,retry_mode,number(a[3]),number(a[4]),enabled("--fail-fast"),enabled("--strict"),if bracket<0 {str("")} else {str(a[2][bracket+1..case_filter])},copy(prior)};
    schedule(pending,opts,jobs,results);
    if rows_mode {
        var listed=0;
        var listed_out:u8[>..]=[];
        for id in ids {
            var found=false;
            for result in results {if result.id==id {found=true; break;}}
            if !found {continue;}
            for result in results {
                if result.id!=id {continue;}
                if result.rows.len==0 || result.message.len>0 {format(listed_out,key(id),"\n"); listed++;}
                for row in result.rows {format(listed_out,key(id),"[",row_id(row),"]\n"); listed++;}
            }
        }
        if listed==0 {abort("no rows matched");}
        if !write_file(str(a[8],".rows"), listed_out) {abort(str(a[8],".rows"));}
        return;
    }
    if jobs>1 && !enabled("--fail-fast") {
        for r in results {durations[r.id]=r.ns;}
        var times:u8[>..]=[];
        for ns,i in durations {format(times,i," ",ns,"\n");}
        if !write_file_atomic(path,times) {abort("duration history");}
    }
    var order:Result&?[total_tests]=[null;total_tests];
    for result in results {order[result.id] .= result;}
    var failed=0;var skipped=0;var passed=0;var pending_count=0;var cases_count=0;var assertion_count=0;var approval_count=0;
    var jsonl:u8[>..]=[];var junit:u8[>..]=[];var failures:u8[>..]=[];var approval_paths:u8[>..]=[];
    var count=0;
    let timing=enabled("--timings") || enabled("--verbose");let quiet=enabled("--quiet");
    fn emit(label:u8[:],bad:bool,skip_row:bool,pending_row:bool,ns:i64,msg:u8[:],iterations:i64,mark_done:bool){
        count++;
        report(label,bad,skip_row,pending_row,ns,msg,iterations,jsonl,junit,a[6].len>0,a[7].len>0);
        if bad {format(failures,"fail ",label,"\n");}
        else if !skip_row && !pending_row && mark_done {format(failures,"done ",label,"\n");}
        if timing {print(tag,label,": ",ns," ns");}
        if bad {failed++; print(tag,"FAIL ",label,": ",msg);}
        else if skip_row {skipped++;print(tag,"SKIP ",label,": ",msg);}
        else if pending_row {pending_count++;print(tag,"PENDING ",label,": ",msg);}
        else {passed++; if !quiet {print(tag,"PASS ",label);}}
    }
    for id in ids {
        let r=order[id];
        if !r {if opts.fast {continue;} abort("missing result");}
        cases_count+=r.cases;
        assertion_count+=r.assertions;
        if r.approvals.len>0 {
            for pathline in split(r.approvals,'\n') {
                if pathline.len==0 {continue;}
                approval_count++;
                approval_paths.append(pathline); approval_paths.push('\n');
                print(tag,"APPROVE ",key(id),": ",pathline);
            }
        }
        for row in r.rows {
            let bad=row_bad(row); let skip_row=row_skipped(row); let pending_row=row_pending(row);
            let failure=diagnostic(row_message(row));
            let row_ns=if r.ns>0 && timing {row.ns} else {row.ns};
            emit(str(key(id),"[",row_id(row),"]"),bad,skip_row,pending_row,row_ns,failure,1,true);
        }
        let parent_done=!r.partial && !r.pending && !r.skipped && !r.failed && bracket<0 && opts.selected<0 && !opts.fast;
        if r.rows.len==0 || r.message.len>0 {emit(key(id),r.failed && !r.skipped && !r.pending,r.skipped,r.pending,r.ns,diagnostic(r.message),r.cases,parent_done);}
        else if parent_done {format(failures,"done ",key(id),"\n");}
        for verified in r.verified {format(failures,"done ",key(id),"[seed=",verified.seed,",case=",verified.index,"]\n");}
    }
    let function_count=results.len;
    let summary=str(passed," passed, ",failed," failed, ",skipped," skipped; ",cases_count," iterations; functions=",function_count,", assertions=",assertion_count,", pending=",pending_count,", approved=",approval_count,", seed=",opts.seed);
    print(tag,summary);
    if a[6].len>0 {
        var summary_line:u8[>..]=[];
        format(summary_line,"{\"type\":\"summary\",\"label\":");
        json::format_string(summary_line,label);
        summary_line.append(",\"suite\":");
        json::format_string(summary_line,suite_name);
        format(summary_line,",\"passed\":",passed,",\"failed\":",failed,",\"skipped\":",skipped,",\"pending\":",pending_count,",\"approved\":",approval_count,",\"functions\":",function_count,",\"iterations\":",cases_count,",\"assertions\":",assertion_count,",\"seed\":",opts.seed,"}\n");
        jsonl.append(summary_line);
        if !write_file(a[6],jsonl) {abort(a[6]);}
    }
    var label_xml:u8[>..]=[]; xml(label_xml,label);
    if a[7].len>0 && !write_file(a[7],str("<testsuite tests=\"",count,"\" failures=\"",failed,"\" skipped=\"",skipped,"\" pending=\"",pending_count,"\" approved=\"",approval_count,"\" functions=\"",function_count,"\" iterations=\"",cases_count,"\" assertions=\"",assertion_count,"\" suite=\"",suite_xml,"\" label=\"",label_xml,"\">\n",junit,"</testsuite>\n")) {abort(a[7]);}
    if approval_paths.len>0 {
        var log:u8[>..]=[];
        if env("GOOSE_TEST_APPROVE_LOG",log) && log.len>0 {
            append_file(log,str("suite ",suite_name," label ",label,"\n",approval_paths));
        }
    }
    let fail_on_skipped=enabled("--fail-on-skipped");
    var final_rc=0;
    if failed>0 {final_rc=1;}
    else if fail_on_skipped && (skipped>0 || pending_count>0) {
        print(tag,"FAILED: skipped/pending outcomes are not allowed by --fail-on-skipped");
        final_rc=1;
    } else if passed==0 && (skipped>0 || pending_count>0) && !enabled("--allow-skipped") {
        print(tag,"UNRUN: no passing outcomes (",skipped," skipped, ",pending_count," pending); pass --allow-skipped to permit this");
        final_rc=4;
    }
    format(failures,"complete ",final_rc,"\n");
    if !direct && !write_file_atomic(a[8],failures) {abort(a[8]);}
    if final_rc>0 {exit(final_rc);}
}
