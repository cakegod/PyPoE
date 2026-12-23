let a=args();
let retry_mode=a.len==12 && a[9]=="1";
fn load_prior(retry:bool)->u8[>..] {
    var prior:u8[>..]=[];
    if a.len==12 && a[10].len>0 && !read_file(a[10],prior) && retry {abort("missing history");}
    return prior;
}
let prior=load_prior(retry_mode);
struct Options {timed:bool,retry:bool,seed:i64,selected:i64,fast:bool,strict:bool,label:u8[],history:u8[]}
struct Result {id:i64,failed:bool,skipped:bool,partial:bool,cases:i64,ns:i64,message:u8[],rows:Row[]=[],verified:RetryCase[]=[]}
fn run_one(id:i64,opts:Options&) -> Result {
    let partial=opts.retry && opts.history.len>0 && find(opts.history,str("\n",key(id),"\n"))<0;
    var t=Test {timed:opts.timed,retry:if partial {opts.history[..]} else {""},row_filter:opts.label,fail_fast:opts.fast,strict:opts.strict,name:key(id),id:id,seed:opts.seed,selected:opts.selected};
    if opts.history.len>0 {
        let prefix=str(key(id),"[");
        for entry in split(opts.history,'\n') {
            if !starts_with(entry,prefix) || !ends_with(entry,"]") {continue;}
            let inside=entry[prefix.len..entry.len-1];
            if partial {t.retries.insert(inside,true);}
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
    if (!t.incomplete || (t.in_generated && t.callbacks==0)) && t.iteration>=0 && message.len>0 {
        let index=t.iteration;
        let row_ns=if t.timed {clock_ns()-t.case_start} else {0};
        if t.skipped {
            if t.strict {
                message.append(" (unexpected skip)");
                t.rows.push(Row {id:RowId.Named {label:generated_label(t.seed,index)},outcome:Outcome.Fail {message:copy(message)},ns:row_ns});
                t.failed=true;
            } else {
                t.rows.push(Row {id:RowId.Named {label:generated_label(t.seed,index)},outcome:Outcome.Skip {message:copy(message)},ns:row_ns});
            }
            t.skipped=false;
        } else {
            t.rows.push(Row {id:RowId.Named {label:generated_label(t.seed,index)},outcome:Outcome.Fail {message:copy(message)},ns:row_ns});
            t.failed=true;
            if t.selected<0 && t.retry.len==0 {
                for retry in t.prior {
                    if retry.seed==t.seed && retry.index>=0 && retry.index<index {t.verified.push(RetryCase {retry.seed,retry.index});}
                }
            }
        }
        t.incomplete=false; t.iteration=-1; message.clear();
    }
    if t.strict && (t.skipped || (message.len==0 && t.assertions==0 && t.rows.len==0 && t.verified.len==0)) {
        return Result {id:id,failed:true,skipped:false,partial:partial,cases:t.checks,ns:ns,message:diagnostic(str(if t.skipped {"unexpected skip: "} else {"no assertions"},message)),rows:copy(t.rows),verified:copy(t.verified)};
    }
    return Result {id:id,failed:t.failed || (message.len!=0 && !t.skipped),skipped:t.skipped,partial:partial,cases:t.checks,ns:ns,message:diagnostic(message),rows:copy(t.rows),verified:copy(t.verified)};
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

    if a.len!=12 {abort("use goose-test");}
    var ids:i64[>..]=[];
    let bracket=find(a[2],"["); let case_filter=find(a[2],"]");
    if bracket>=0 && (!ends_with(a[2],"]") || bracket+2>=a[2].len) {abort("invalid case filter");}
    let pattern=if bracket<0 {a[2]} else {a[2][..bracket]};
    for i in total_tests {
        if pattern.len>0 && find(key(i),pattern)<0 {continue;}
        if retry_mode && find(prior,str("\n",key(i),"\n"))<0 && find(prior,str("\n",key(i),"["))<0 {continue;}
        ids.push(i);
        if a[1]=="list" {print(name(i));}
    }
    if ids.len==0 {abort("no matching tests");}
    if a[1]=="list" {return;}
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
    if jobs>1 && !enabled("--fail-fast") {
        for r in results {durations[r.id]=r.ns;}
        var times:u8[>..]=[];
        for ns,i in durations {format(times,i," ",ns,"\n");}
        if !write_file_atomic(path,times) {abort("duration history");}
    }
    var order:Result&?[total_tests]=[null;total_tests];
    for result in results {order[result.id] .= result;}
    var failed=0;var skipped=0;var cases_count=0;
    var jsonl:u8[>..]=[];var junit:u8[>..]=[];var failures:u8[>..]=[];
    var count=0;
    let timing=enabled("--timings") || enabled("--verbose");let quiet=enabled("--quiet");
    fn emit(label:u8[:],bad:bool,skip_row:bool,ns:i64,msg:u8[:],iterations:i64,mark_done:bool){
        count++;
        report(label,bad,skip_row,ns,msg,iterations,jsonl,junit,a[6].len>0,a[7].len>0);
        if bad {format(failures,"fail ",label,"\n");}
        else if !skip_row && mark_done {format(failures,"done ",label,"\n");}
        if timing {print(label,": ",ns," ns");}
        if bad {failed++; print("FAIL ",label,": ",msg);}
        else if skip_row {skipped++;print("SKIP ",label,": ",msg);}
        else if !quiet {print("PASS ",label);}
    }
    for id in ids {
        let r=order[id];
        if !r {if opts.fast {continue;} abort("missing result");}
        cases_count+=r.cases;
        for row in r.rows {
            let bad=row_bad(row); let skip_row=row_skipped(row);
            emit(str(key(id),"[",row_label(row),"]"),bad,skip_row,row.ns,diagnostic(row_message(row)),1,true);
        }
        let parent_done=!r.partial && bracket<0 && opts.selected<0 && !opts.fast;
        if r.rows.len==0 || r.message.len>0 {emit(key(id),r.failed && !r.skipped,r.skipped,r.ns,diagnostic(r.message),r.cases,parent_done);}
        else if parent_done {format(failures,"done ",key(id),"\n");}
        for verified in r.verified {format(failures,"done ",key(id),"[seed=",verified.seed,",case=",verified.index,"]\n");}
    }
    print(count-failed-skipped," passed, ",failed," failed, ",skipped," skipped; ",cases_count," iterations");
    if a[6].len>0 && !write_file(a[6],jsonl) {abort(a[6]);}
    if a[7].len>0 && !write_file(a[7],str("<testsuite tests=\"",count,"\" failures=\"",failed,"\" skipped=\"",skipped,"\">\n",junit,"</testsuite>\n")) {abort(a[7]);}
    format(failures,"complete ",if failed>0 {1} else {0},"\n");
    if !write_file_atomic(a[8],failures) {abort(a[8]);}
    if failed>0 {exit(1);}
}
