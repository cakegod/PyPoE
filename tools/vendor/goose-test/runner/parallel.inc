struct Batch {opts:Options, ids:i64[]}
thread_fn work(batch:Batch) {
    for id in batch.ids {
        let result=run_one(id,batch.opts);
        let failed=result.failed;
        qput(result);
        if failed && batch.opts.fast {return;}
    }
}
// Drain every result currently queued. Each lane's cursor advances only for
// results that arrived, so a later wait can account for exactly one crash.
fn drain(results:Result[>..]&, ids:i64[:], lane:i64[:], cursor:i64[>..]&, n:i64) {
    loop {
        let result,ok=qpoll<Result>();
        if !ok {break;}
        let k=lane[result.id];
        assert(cursor[k]<ids.len && ids[cursor[k]]==result.id);
        cursor[k]+=n;
        results.push(copy(result));
    }
}
// Bounded batches cap queued results; draining after each join keeps memory
// bounded and still detects crashes in time to reschedule unfinished work.
fn schedule(ids:i64[:],opts:Options&,jobs:i64,results:Result[>..]&) {
    let n=min(min(max(1,jobs),hardware_threads()),ids.len);
    let batch_size=128;
    var cursor:i64[>..]=[];
    var lane=[0;total_tests];
    for i in n {cursor.push(i);}
    for id,i in ids {lane[id]=i%n;}
    while results.len<ids.len {
        let before=results.len;
        var stop=false;
        var workers:i64[>..]=[];
        for k in n {
            var batch:i64[>..]=[];
            var pos=cursor[k];
            while pos<ids.len && batch.len<batch_size {
                batch.push(ids[pos]);
                pos+=n;
            }
            workers.push(if batch.len==0 {-1} else {thread_spawn_contained(work,Batch {copy(opts),copy(batch)})});
        }
        for worker,k in workers {
            if worker<0 {continue;}
            var msg:u8[>..]=[];
            let ok=thread_wait(worker,msg);
            if !ok && msg.len==0 {msg.append("worker aborted");}
            drain(results,ids,lane,cursor,n);
            if !ok {
                let i=cursor[k];
                assert(i<ids.len);
                cursor[k]+=n;
                results.push(Result {id:ids[i],failed:true,skipped:false,pending:false,partial:false,cases:0,assertions:0,ns:0,message:diagnostic(msg)});
            }
        }
        drain(results,ids,lane,cursor,n);
        if opts.fast {
            for r in results {if r.failed {stop=true; break;}}
            if stop {break;}
        }
    }
}
