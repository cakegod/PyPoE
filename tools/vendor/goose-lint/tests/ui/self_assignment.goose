fn main() {
    var x = 1;
    x = x;
    var y = 2;
    {
        y = y;
    }
    print(x, y);
}
