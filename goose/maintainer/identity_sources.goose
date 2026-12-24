namespace maintainer;
import std;
import json;
import dictionary;
import source from "../source";
import profiling from "../profiling";

// The scope-level page/row claims are independent of the requested identity.
// A partial corpus can be useful, but duplicated pages or revision owners
// cannot silently produce distinct unique identities across its artifacts.
fn identity_page_claim(index:IdentityIndex&,scope:u8[:],role:u8[:],value:u8[:])->bool {
    let claim=str(scope,"\t",role,"\t",value);
    if index.arena.len>identity_max_bytes-claim.len||index.page_keys.contains(claim){return false;}
    index.page_keys.insert(identity_save(index,claim),true);
    return true;
}
fn identity_wiki(index:IdentityIndex&,scope:u8[:],artifact:u8[:],sha256:u8[:],raw:u8[:],format:CorpusFormat)->bool {
    if index.failed||raw.len==0||raw.len>corpus_max_batch||!source::valid_sha256(sha256)||source::sha256_hex(raw)!=sha256 {index.failed=true;return false;}
    let src=identity_source(index,scope,artifact,sha256);if src<0{return false;}
    var ordinal=0;var valid=true;
    let parsed=corpus_pages(raw,format){title,ns,pageid,latest,revision,model,content,offset,length=>
        if valid {
            valid=identity_page_claim(index,scope,"pageid",str(pageid))&&identity_page_claim(index,scope,"revision",str(revision))&&identity_page_claim(index,scope,"title",title);
            if valid && model=="wikitext" {
                var facts=profiling::Facts{};var evidence=str("");
                valid=scan_game_page(facts,evidence,title,revision,content);
                var held=latest>revision;
                // Keep literal held identities as competitors rather than
                // upgrading them or pretending they were absent.
                for row in split(evidence,'\n'){
                    if row.len==0{continue;}
                    let fields=split(row,'\t');if fields.len!=7{valid=false;break;}
                    if fields[1]=="game identity unresolved"{held=true;}
                }
                if valid {
                    for row in split(evidence,'\n'){
                        if row.len==0{continue;}let fields=split(row,'\t');
                        if fields[1]=="game identity" {
                            let line=plan_natural(fields[5]);
                            if line<1||line>1+wiki_lines(content)||fields[0]!=str("Page:",title)||fields[3]!=title||plan_natural(fields[4])!=revision||
                                !contains(["direct","candidate"],fields[6])||!identity_add(index,src,fields[2],str("PageId:",pageid),str("pageid/",pageid,"/revision/",revision,"/line/",line),ordinal,held||fields[6]!="direct",str("PageId:",pageid)) {valid=false;break;}
                        }
                    }
                }
            }
        }
        ordinal++;
    };
    index.failed=!parsed||!valid||index.failed;
    return !index.failed;
}

// Project only exact literal IDs from the existing verified official source
// replay. Nodes and overrides are distinct maps; callers choose one explicitly
// and must use distinct scopes if comparing both.
fn identity_official_rows(index:IdentityIndex&,src:i32,rows:u8[:],kind:u8[:],map:u8[:])->bool {
    // Internal adapter for one caller that already replayed the pinned raw
    // source (e.g. identity + graph topology in the same visit). This is
    // not a verifier for arbitrary user-provided sidecar bytes.
    if index.failed||src<0||src>=index.sources.len||!contains(["nodes","skillOverrides"],map)||!identity_kind_valid(kind)||!starts_with(rows,topology_rows_header) {index.failed=true;return false;}
    let prefix=if map=="nodes"{"TreeNode:"}else{"TreeSkillOverride:"};
    for row,ordinal in split(rows,'\n'){
        if ordinal==0||row.len==0{continue;}let f=split(row,'\t');
        if f.len!=7 {index.failed=true;return false;}
        if f[3]!="id"||!starts_with(f[2],prefix)||f[2]=="TreeNode:root"{continue;}
        if f[6]!="raw" {continue;} // null/empty IDs never match
        if !starts_with(f[4],"="){index.failed=true;return false;}
        var nodes:json::Node[>..]=[];var decoded=str("");let value,error=json::parse(f[4][1..],nodes,decoded);
        let id,ok=json::as_string(value);
        if error.len>0||!ok||!identity_text(id)||!identity_add(index,src,str(kind,":",id),f[2],f[1],ordinal-1,false,f[2]){index.failed=true;return false;}
    }
    return true;
}
fn identity_official(index:IdentityIndex&,scope:u8[:],artifact:u8[:],capture:OfficialTreeCapture,raw:u8[:],kind:u8[:],map:u8[:]="nodes")->bool {
    if index.failed||!contains(["nodes","skillOverrides"],map)||!identity_kind_valid(kind) {index.failed=true;return false;}
    let src=identity_source(index,scope,artifact,capture.sha256);if src<0{return false;}
    var valid=true;
    let parsed=with_official_tree(capture,raw){manifest,rows=>valid=identity_official_rows(index,src,rows,kind,map);};
    index.failed=!parsed||!valid||index.failed;return !index.failed;
}

// Only the actual qualified requested field (not its output label) can be
// designated as an ID. This is a declared mapping, never a proof of schema
// uniqueness or of the writer/revision behind a captured Cargo row.
fn identity_cargo_field(field:u8[:])->bool {
    return field=="id"||field=="Id"||ends_with(field,"_id")||ends_with(field,"Id");
}
fn identity_cargo(index:IdentityIndex&,scope:u8[:],artifact:u8[:],request:u8[:],response:u8[:],capture:CargoCapture,qualified_field:u8[:],kind:u8[:])->bool {
    if index.failed||!cargo_capture_valid(capture,request,response)||!identity_kind_valid(kind) {index.failed=true;return false;}
    var doc:json::Node[>..]=[];var decoded=str("");let root,error=json::parse(request,doc,decoded);
    var tables:CargoAlias[>..]=[];var columns:CargoColumn[>..]=[];var joins:CargoJoin[>..]=[];
    let limit=cargo_request(root,tables,columns,joins);let owner,field=cargo_qualified(tables,qualified_field);
    var selected=-1;
    if owner>=0&&identity_cargo_field(field){
        for c,i in columns {
            if c.owner==owner&&c.field==field {
                if selected>=0{index.failed=true;return false;}selected=i;
            }
        }
    }
    if limit<0||selected<0 {index.failed=true;return false;}
    let src=identity_source(index,scope,artifact,capture.response_sha256);if src<0{return false;}
    let parsed,total,warned,continued=cargo_capture_rows(response,tables,columns,limit,joins){ordinal,values,arena,pids=>
        let v=values[selected];
        // Real ID columns are scalar text or integer. Null/empty/dynamic
        // values are absent observations, never a manufactured identity.
        let id:u8[>..]=if v.kind==CargoValueKind.Text{arena[v.at..v.at+v.len]}else if v.kind==CargoValueKind.Integer{str(v.number)}else{""};
        fn identity_cargo_field_row()->bool {
            if v.kind==CargoValueKind.Null||v.kind==CargoValueKind.Text&&id.len==0{return true;}
            if !identity_text(id){return false;}
            let loc=str("cargoquery/",ordinal,"/title/",columns[selected].label,"/request/",capture.request_sha256,
                if pids[owner]>0{str("/pageid/",pids[owner])}else{str("")});
            let owner_key:u8[>..]=if pids[owner]>0{str("PageId:",pids[owner])}else{str("")};
            return identity_add(index,src,str(kind,":",id),str("CargoRow:",ordinal),loc,ordinal,false,owner_key);
        }
        identity_cargo_field_row()
    };
    // A warning/continuation is not a validated bounded sample. Fail closed,
    // rather than producing a misleadingly unique row from an incomplete query.
    index.failed=!parsed||warned||continued||index.failed;return !index.failed;
}
