// Preserve readable UTF-8. Invalid byte sequences, C0 controls and XML
// noncharacters are rendered as ASCII byte escapes, never raw terminal codes.
fn diagnostic(raw:u8[:])->u8[>..] {
    var result:u8[>..]=[];
    var i=0;
    let hex="0123456789abcdef";
    while i<raw.len {
        let c=raw[i];
        if c<128 {
            if (c>=32 && c<127) || c==10 || c==9 {result.push(c);i++;continue;}
        } else {
            let width=if c<194 {0} else if c<224 {2} else if c<240 {3} else if c<245 {4} else {0};
            if width>0 && width<=raw.len-i {
                let part=raw[i..i+width];
                var valid=true;
                each_utf8(part) {cp => if (cp==65533 && part!="\xef\xbf\xbd") || cp==65534 || cp==65535 || cp<160 {valid=false;}};
                if valid {result.append(part);i+=width;continue;}
            }
        }
        result.append("\\x");result.push(hex[c>>4]);result.push(hex[c&15]);i++;
    }
    return result;
}
fn xml(out:u8[>..]&, text:u8[:]) {
    for c in text {
        if c=='&' {out.append("&amp;");}
        else if c=='<' {out.append("&lt;");}
        else if c=='>' {out.append("&gt;");}
        else if c=='"' {out.append("&quot;");}
        else if c>=32 || c=='\n' || c=='\t' || c=='\r' {out.push(c);}
    }
}
fn report(label:u8[:],bad:bool,skipped:bool,pending:bool,ns:i64,msg:u8[:],iterations:i64,jsonl:u8[>..]&,junit:u8[>..]&,want_json:bool,want_xml:bool) {
    var backend:u8[>..]=[];
    if !env("GT_LABEL",backend) {backend.clear();}
    if want_json {
        jsonl.append("{\"name\":");json::format_string(jsonl,label);
        jsonl.append(",\"label\":");json::format_string(jsonl,backend);
        jsonl.append(",\"status\":");json::format_string(jsonl,if bad {"fail"} else if skipped {"skip"} else if pending {"pending"} else {"pass"});
        format(jsonl,",\"iterations\":",iterations,",\"ns\":",ns,",\"message\":");
        json::format_string(jsonl,msg);jsonl.append("}\n");
    }
    if want_xml {
        junit.append("<testcase name=\"");xml(junit,label);junit.append("\"");
        if backend.len>0 {junit.append(" classname=\"");xml(junit,backend);junit.append("\"");}
        junit.append(">");
        if bad {junit.append("<failure>");xml(junit,msg);junit.append("</failure>");}
        if skipped {junit.append("<skipped type=\"skip\" message=\"");xml(junit,msg);junit.append("\"/>");}
        if pending {junit.append("<skipped type=\"pending\" message=\"");xml(junit,msg);junit.append("\"/>");}
        junit.append("</testcase>\n");
    }
}
