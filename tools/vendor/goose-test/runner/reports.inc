import json;
fn xml(out:u8[>..]&, text:u8[:]) {
    for c in text {
        if c=='&' {out.append("&amp;");}
        else if c=='<' {out.append("&lt;");}
        else if c=='>' {out.append("&gt;");}
        else if c=='"' {out.append("&quot;");}
        else if c>=32 || c=='\n' || c=='\t' || c=='\r' {out.push(c);}
    }
}
fn report(r:Result&,jsonl:u8[>..]&,junit:u8[>..]&,want_json:bool,want_xml:bool) {
    if want_json {
        jsonl.append("{\"name\":");json::format_string(jsonl,name(r.id));
        jsonl.append(",\"status\":");json::format_string(jsonl,if r.failed {"fail"} else if r.skipped {"skip"} else {"pass"});
        format(jsonl,",\"iterations\":",r.cases,",\"ns\":",r.ns,",\"message\":");
        json::format_string(jsonl,r.message);jsonl.append("}\n");
    }
    if want_xml {
        junit.append("<testcase name=\"");xml(junit,name(r.id));junit.append("\">");
        if r.failed {junit.append("<failure>");xml(junit,r.message);junit.append("</failure>");}
        if r.skipped {junit.append("<skipped message=\"");xml(junit,r.message);junit.append("\"/>");}
        junit.append("</testcase>\n");
    }
}
