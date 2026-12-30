import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing;

const pin = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const commit_pin = "abcdabcdabcdabcdabcdabcdabcdabcdabcdabcd";

const article_source = "{\"batchcomplete\":true,\"query\":{\"pages\":[{\"pageid\":12,\"ns\":0,\"title\":\"Same name\",\"lastrevid\":22,\"revisions\":[{\"revid\":22,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Item\\n|class_id=Ring\\n|metadata_id=Metadata/Items/A\\n|name=Same name}}\"}}}]},{\"pageid\":13,\"ns\":10012,\"title\":\"Area:Same name\",\"lastrevid\":23,\"revisions\":[{\"revid\":23,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Area\\n|id=World_A\\n|name=Same name}}\"}}}]}]}}";
const official_raw = "{\"tree\":\"generic\",\"classes\":[{\"ascendancies\":[]}],\"nodes\":{\"root\":{\"in\":[],\"out\":[]},\"1\":{\"skill\":1,\"id\":\"P1\",\"name\":\"Same name\",\"in\":[],\"out\":[]},\"2\":{\"skill\":2,\"id\":\"P2\",\"name\":\"Same name\",\"in\":[],\"out\":[]}},\"skillOverrides\":{\"1\":{\"skill\":1,\"id\":\"P1\",\"name\":\"Other name\"}}}";
