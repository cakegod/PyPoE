fn schedule(ids:i64[:],opts:Options&,jobs:i64,results:Result[>..]&) {
    for id in ids {
        if opts.fast {
            let result=run_one(id,opts);
            let stop=result.failed;
            results.push(copy(result));
            if stop {break;}
        } else {
            results.push(run_one(id,opts));
        }
    }
}
