import std;
import os;

// Help and command words share read-only storage. Only the chosen path is
// decoded, so normal exports never parse the help text or shell scripts.
struct Command {
    program:       const u8[:],
    children:      const u8[:],
    options:       const u8[:],
    directories:   const u8[:],
    required:      const u8[:],
    text:          const u8[:],
    local_options: const u8[:],
    summary:       const u8[:],
    rules:         const u8[:],
}

struct OptionRule {
    found:    bool,
    values:   const u8[:],
    fallback: const u8[:],
    kind:     const u8[:],
}

fn option_rule(command: Command, flag: u8[:]) -> OptionRule {
    var rest = command.rules;
    while rest.len > 0 {
        let rule, tail, more = split_once(rest, ';');
        let name, spec, ok = split_once(rule, '|');
        if ok && name == flag {
            let choices, options, ok = split_once(spec, '|');
            let fallback, kind, found = split_once(options, '|');
            return OptionRule { ok && found, choices, fallback, kind };
        }
        if !more { break; }
        rest = tail;
    }
    return OptionRule { false, "", "", "" };
}

fn command_info(program: u8[:]) -> Command {
    var rest = embed_file("../.cache/goose/commands.tsv");
    while rest.len > 0 {
        let row, after, more = split_once(rest, '\n');
        let name, spec, ok = split_once(row, '\t');
        if name == program && ok {
            let parts = split(spec, '\t');
            let first, a = parse_int(parts[4]);
            let last, b = parse_int(parts[5]);
            if a && b {
                return Command { name, parts[0], parts[1], parts[2], parts[3], embed_file("../.cache/goose/commands.bin")[first..last], parts[6], parts[7], parts[8] };
            }
            break;
        }
        if !more { break; }
        rest = after;
    }
    fail("Invalid embedded command index.");
    return Command {};
}

fn command_word(words: u8[:], name: u8[:]) -> bool {
    if name.len == 0 { return false; }
    for word in split(words, ' ') { if word == name { return true; } }
    return false;
}

fn command_error(command: Command&, message: u8[:]) {
    write_stderr(str(command.program, ": ", message, "\nTry: ", command.program, " --help\n"));
    exit(2);
}

fn command_hint(words: u8[:], query: u8[:], prefix: u8[:]) -> u8[>..] {
    var score = 0.6;
    var pick: const u8[:] = "";
    for word in split(words, ' ') {
        let rank = similarity(query, word);
        if rank > score || (rank == score && compare(word, pick) > 0) { score = rank; pick = word; }
    }
    if pick.len == 0 { return str(""); }
    return str("\nDid you mean '", prefix, pick, "'?");
}

fn subcommand(command: Command&, name: u8[:]) -> Command {
    if !command_word(command.children, name) {
        let hint = command_hint(command.children, name, str(command.program, " "));
        command_error(command, str("argument COMMAND: invalid choice: '", name, "'", hint));
    }
    return command_info(str(command.program, " ", name));
}

// An unrecognised flag may have a password attached. Only echo its name,
// including when it follows short switches in a cluster.
fn unknown_option(command: Command&, arg: u8[:]) {
    let name, value, eq = split_once(arg, '=');
    let flag = if starts_with(name, "--") || name.len <= 2 { name } else { name[..2] };
    let hint = command_hint(command.options, flag, "");
    command_error(command, str("unrecognized arguments: ", flag, hint));
}

fn check_directory(command: Command&, option: u8[:], value: u8[:]) {
    if value == "-" { command_error(command, str("argument ", option, ": expected a directory, not stdout")); }
    if file_exists(value) && !is_dir(value) {
        command_error(command, str("argument ", option, ": expected a directory, found a file: ", value));
    }
}
