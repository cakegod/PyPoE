import binary;
import game from "../game";
import std;
import testing;
import .packed_helpers;

fn mixed_numbers(t: Test&) {
    mixed_numbers(t);
}

fn alignment(t: Test&) {
    alignment(t);
}

fn packed_kinds(t: Test&) {
    for width in [4, 8] {
        t.it(str("width", width, "_bool")) { packed(t, width, "bool", 1, 1, game::Kind.Flag); };
        t.it(str("width", width, "_byte")) { packed(t, width, "byte", 1, -127, game::Kind.Signed); };
        t.it(str("width", width, "_ubyte")) { packed(t, width, "ubyte", 1, 254, game::Kind.Unsigned); };
        t.it(str("width", width, "_short")) { packed(t, width, "short", 2, -32767, game::Kind.Signed); };
        t.it(str("width", width, "_ushort")) { packed(t, width, "ushort", 2, 65534, game::Kind.Unsigned); };
        t.it(str("width", width, "_int")) { packed(t, width, "int", 4, -2147483647, game::Kind.Signed); };
        t.it(str("width", width, "_uint")) { packed(t, width, "uint", 4, 4294967294, game::Kind.Unsigned); };
        t.it(str("width", width, "_long")) { packed(t, width, "long", 8, -9223372036854775807, game::Kind.Signed); };
        // Unsigned values use the same raw i64 bits as row references.
        t.it(str("width", width, "_ulong")) { packed(t, width, "ulong", 8, -2, game::Kind.Unsigned); };
        t.it(str("width", width, "_float")) { packed(t, width, "float", 4, -16843010, game::Kind.Float); };
        t.it(str("width", width, "_double")) { packed(t, width, "double", 8, 4294967295, game::Kind.Float); };
        t.it(str("width", width, "_nulls")) { nulls(t, width); };
    }
}
