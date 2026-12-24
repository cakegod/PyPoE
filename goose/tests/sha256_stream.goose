import game from "../game";
import source from "../source";
import std;
import testing from "../../tools/vendor/goose-test/testing";
struct Vector { size: i64, digest: const u8[:] }
fn test_sha256_boundaries(t: Test&) {
    for vector in [
        Vector { 0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" },
        Vector { 1, "e7cf46a078fed4fafd0b5e3aff144802b853f8ae459a4f0c14add3314b7cc3a6" },
        Vector { 2, "cdc63a6325d5fa92515578c0b418e6eeec1c6d085937a24fc43c2126ea517457" },
        Vector { 3, "b39fad1a1075f64570b3226d339ea818f9c66ecd2f1c59fd8b9c5a32b54c513f" },
        Vector { 7, "e759cdfe6d8119afd0dccf1b85394ff66d02636fd01db3189dae43e91e3c1385" },
        Vector { 31, "0cc420417cb6a768e632bf1be8d1f197c9c0e9dd1dd2021e3bd37c46cee0516f" },
        Vector { 54, "0b35cded48f546833dc4e93133ffc3d7e05c7e41842f4accc39c6e04204c8dde" },
        Vector { 55, "2900465fcb533e05a158fd2b3be0e5e3b03740d83060aa3580e0d98a96bf2384" },
        Vector { 56, "31454ff48ef36af2f08fd511bdc37d9d5855ac23e992e5ff5445cb6b7674a674" },
        Vector { 57, "bcc0a5d3791b985b7550e04ca660a6c63a589ba1edd2283c8e110e5b515df124" },
        Vector { 58, "625f50f0c121a43afb524b104e3edf8eacf001ffd8795ac11609f458bb4c9003" },
        Vector { 59, "5a85bd878ca7ff9e9a89748f613bf443cf10d199662c21e7115fca98262fa411" },
        Vector { 60, "35d6f8129baac2bc4427ae4f5d831acde4a59233146da0e0524cd6b445ff6982" },
        Vector { 61, "de1025bf69990152626ae709c870a15a907a1775ecf669fb3d4955a4ee23a3da" },
        Vector { 62, "88908d0c7953bf0924d1e1e6f494578300aab9c32e4312f1e733832ff57d8bff" },
        Vector { 63, "5f6401b96532c36de4e65beec0409b69b1d181864c8009b7a04f43e5d56350d1" },
        Vector { 64, "94eb5de4943613fd048dc93393ab06877405faa39c11f53e9386083339833e7e" },
        Vector { 65, "fc518669b6eb4b4dd91827ecacef86689c725bd5bab888fd3b26dbb196eec954" },
        Vector { 66, "65d7b2dbf0f1402f1c5e0d31165ae5a2660417bb118185f8e802ff2433b10b61" },
        Vector { 118, "f3283313d4f923cd7202ee64fa023aa6daa492bc7838b9f970d24a9f8cc62a93" },
        Vector { 119, "b0dc41b1a384e2f1203f0351b38fbeaafceef577ce1191d5bfc25da39f721eae" },
        Vector { 120, "5df24dd802ac26132ce608dcb5f09841eef039ee0f152acf98d26d17fe4e88e6" },
        Vector { 121, "5ed5a129bb49444fe2585d785920135a02f64350edf57c5f3ce7605b86f39039" },
        Vector { 122, "8419642ca144c4337525ba61c1f2d3d291449fd49c86eaa902ea1eb756865794" },
        Vector { 123, "b9b8bc6127b8c9e1396cc2081b5181edc2a264746b6038b094e49b7ea8a98a46" },
        Vector { 124, "3dc980ced4e4687929dd079c84fe8e6e4b3d6a80435a68bb3ad4bb860ea63b80" },
        Vector { 125, "7e4f5abad35b869cb65368b12294c008848db0e48c513f6eab6c768daabe73ab" },
        Vector { 126, "8513afe4abd1c76b2e4959fa30344f1c85bb8acbbf0284f161aa47fbf459e483" },
        Vector { 127, "0fe729ff19257bd6fec853acc2ea355f6b34b58e6c0f684c3e188fcdfcd9baae" },
        Vector { 128, "0aedd4856f8eba0963627336ad5144a9a7dbe12498e6066f0165fc97d8ddee4c" },
        Vector { 129, "4f1757ae4bffbae86d775b831765b75af154d52f7deaa46dd378051a2d3ad57f" },
        Vector { 130, "d35b74124cb85cfac62bfeaf3a9771efab3e0ef88fc43702c35a6efe09467cc1" },
        Vector { 255, "3c835ac0bba7147eaa568a76183d465e72ac456df24b55e01d44dc87be05a971" },
        Vector { 256, "3ef33734daae0e353f132ff5f3241d8f86ba81f851c0b9685149f079c16eb45b" },
        Vector { 257, "08570fb3dfab53bcb3e8f4ca60b7331d9c603460a45d978226e18dd019468d07" },
        Vector { 511, "4c51b4e1960cc998269d0d784119827cb8bf0a5eb077905093cfd359003a21f1" },
        Vector { 512, "08ac48e649b513d133de8324a7c75f166f3347490afcbe447e8df6debf09208b" },
        Vector { 513, "e35cd430689e2ecbee05fe150b03307cf9c28520b4137e29f60229dee702deb1" },
        Vector { 4097, "042a02b55ba342cdd30322331816b6e4bca073f33bdb80149dc74a6f949802f4" },
        Vector { 1048579, "6c193945001535a236c79ce70fae7e6a7ad4ba24c7ac6c79cebc134b0c2359d2" },
    ] { var raw: u8[>..] = []; for i in vector.size { raw.push(((i * 37 + 11) % 256) as u8); } t.equal(source::sha256_hex(raw), vector.digest); }
}
