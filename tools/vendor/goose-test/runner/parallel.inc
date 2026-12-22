struct Batch {opts:Options, ids:i64[]}
thread_fn work(batch:Batch) {
    for id in batch.ids {let result=run_one(id,batch.opts); qput(result); if result.failed && batch.opts.fast {return;}}
}
// Static stripes: after a crash only the first unreported ID in that stripe
// failed. Join before draining the unbounded queue; restart only unfinished work.
fn schedule(ids:i64[:],opts:Options&,jobs:i64,results:Result[>..]&) {
    let n=min(min(max(1,jobs),hardware_threads()),ids.len);
    var cursor:i64[>..]=[];
    var lane=[0;total_tests];
    for i in n {cursor.push(i);}
    for id,i in ids {lane[id]=i%n;}
    while results.len<ids.len {
        var workers:i64[>..]=[];
        for k in n {
            var stripe:i64[>..]=[];
            var i=cursor[k];
            while i<ids.len {
                stripe.push(ids[i]);
                i+=n;
            }
            workers.push(if stripe.len==0 {-1} else {thread_spawn_contained(work,Batch {copy(opts),copy(stripe)})});
        }
        var errors:u8[][>..]=[];
        for worker in workers {
            var msg:u8[>..]=[];
            if worker>=0 && !thread_wait(worker,msg) && msg.len==0 {msg.append("worker aborted");}
            errors.push(copy(msg));
        }
        loop {
            let r,ok=qpoll<Result>();
            if !ok {break;}
            let k=lane[r.id];
            assert(cursor[k]<ids.len && ids[cursor[k]]==r.id);
            cursor[k]+=n;
            results.push(copy(r));
        }
        for error,k in errors {
            if error.len==0 {continue;}
            var i=cursor[k];

            assert(i<ids.len);
            cursor[k]+=n;
            results.push(Result {ids[i],true,false,0,0,diagnostic(error)});
        }
        if opts.fast {break;}
    }
}
