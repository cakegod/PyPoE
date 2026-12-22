struct Batch {seed:i64, selected:i64, ids:i64[]}
thread_fn work(batch:Batch) {
    for id in batch.ids {qput(run_one(id,batch.seed,batch.selected));}
}
// Static stripes: after a crash only the first unreported ID in that stripe
// failed. Join before draining the unbounded queue; restart only unfinished work.
fn schedule(ids:i64[:],seed:i64,selected:i64,jobs:i64,results:Result[>..]&) {
    let n=min(min(max(1,jobs),hardware_threads()),ids.len);
    var finished=[false;total_tests];
    while results.len<ids.len {
        var workers:i64[>..]=[];
        for k in n {
            var stripe:i64[>..]=[];
            var i=k;
            while i<ids.len {
                if !finished[ids[i]] {stripe.push(ids[i]);}
                i+=n;
            }
            workers.push(if stripe.len==0 {-1} else {thread_spawn_contained(work,Batch {seed,selected,copy(stripe)})});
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
            finished[r.id]=true;
            results.push(copy(r));
        }
        for error,k in errors {
            if error.len==0 {continue;}
            var i=k;
            while i<ids.len && finished[ids[i]] {i+=n;}
            assert(i<ids.len);
            finished[ids[i]]=true;
            results.push(Result {ids[i],true,false,0,0,copy(error)});
        }
    }
}
