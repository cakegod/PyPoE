fn schedule(ids:i64[:],opts:Options&,jobs:i64,results:Result[>..]&) {
    for id in ids {let result=run_one(id,opts);results.push(copy(result));if opts.fast && result.failed {break;}}
}
