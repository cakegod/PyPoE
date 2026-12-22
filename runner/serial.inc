fn schedule(ids:i64[:],seed:i64,selected:i64,jobs:i64,results:Result[>..]&) {
    for id in ids {results.push(run_one(id,seed,selected));}
}
