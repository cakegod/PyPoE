struct Result { id:i64, failed:bool, skipped:bool, cases:i64, ns:i64, message:u8[] }
fn run_one(id:i64,seed:i64,selected:i64) -> Result {
    var t=Test {name:name(id),id:id,seed:seed,selected:selected};
    let start=clock_ns();
    let message=execute(t) {invoke(id,t);};
    return Result {id,message.len!=0 && !t.skipped,t.skipped,t.checks,clock_ns()-start,message};
}
fn number(s:u8[:])->i64 {
    let n,ok=parse_int(s);
    if !ok {abort("bad runner argument");} return n;
}
fn key(id:i64)->const u8[:] {
    let full=name(id);
    return full[..find(full," (")];
}
fn main(){
    let a=args();
    if a.len!=11 {abort("use goose-test");}
    var previous:u8[>..]=[];
    if a[9]=="1" && !read_file(a[10],previous) {abort("no previous test run");}
    var ids:i64[>..]=[];
    for i in total_tests {
        if a[2].len>0 && find(key(i),a[2])<0 {continue;}
        if a[9]=="1" && find(previous,str("\n",key(i),"\n"))<0 {continue;}
        ids.push(i);
        if a[1]=="list" {print(name(i));}
    }
    if ids.len==0 {abort("no matching tests");}
    if a[1]=="list" {return;}
    var results:Result[>..]=[];
    schedule(ids,number(a[3]),number(a[4]),number(a[5]),results);
    var order:Result&?[total_tests]=[null;total_tests];
    for result in results {order[result.id] .= result;}
    var failed=0;var skipped=0;var cases_count=0;
    var jsonl:u8[>..]=[];var junit:u8[>..]=[];var failures=str("\n");
    for id in ids {
        let r=order[id];
        assert(r);
        cases_count+=r.cases;
        report(r,jsonl,junit,a[6].len>0,a[7].len>0);
        if r.failed {format(failures,key(id),"\n");}
        if r.failed {failed++; print("FAIL ",name(id),": ",r.message);}
        else if r.skipped {skipped++;print("SKIP ",name(id),": ",r.message);}
        else {print("PASS ",name(id));}
    }
    print(ids.len-failed-skipped," passed, ",failed," failed, ",skipped," skipped; ",cases_count," iterations");
    if a[6].len>0 && !write_file(a[6],jsonl) {abort(a[6]);}
    if a[7].len>0 && !write_file(a[7],str("<testsuite tests=\"",ids.len,"\" failures=\"",failed,"\" skipped=\"",skipped,"\">\n",junit,"</testsuite>\n")) {abort(a[7]);}
    if !write_file(a[8],failures) {abort(a[8]);}
    if failed>0 {exit(1);}
}
