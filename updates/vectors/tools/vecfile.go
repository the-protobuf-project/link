package main

import (
	"fmt"
	"regexp"
	"strings"
)

// kv is one key=value pair of a vector line; the order of the pairs is the order written.
type kv struct{ k, v string }

// vecfile collects the lines of one vector file and counts its cases.
type vecfile struct {
	name  string
	lines []string
	cases int
	seen  map[string]bool
}

var nameRE = regexp.MustCompile("^[a-z0-9_]+$")

// newFile starts a file of the given kind with its first line and a note on how it was made.
func newFile(name, kind string) *vecfile {
	f := &vecfile{name: name, seen: map[string]bool{}}
	f.lines = append(f.lines, "updatevec 1 "+kind,
		"# "+name+": written by updates/vectors/tools (see ../README.md); do not edit by hand.")
	return f
}

// note adds a comment line; a blank line is a note with no text.
func (f *vecfile) note(s string) {
	if s == "" {
		f.lines = append(f.lines, "")
		return
	}
	f.lines = append(f.lines, "# "+s)
}

// format writes the words of a line: the verb, a name when there is one, the pairs, and the result after an arrow.
func format(verb, name string, args []kv, result string) string {
	w := []string{verb}
	if name != "" {
		w = append(w, name)
	}
	for _, a := range args {
		w = append(w, a.k+"="+a.v)
	}
	if result != "" {
		w = append(w, "->", result)
	}
	return strings.Join(w, " ")
}

// raw adds a line that is not a case: a device, pubkey or base line.
func (f *vecfile) raw(verb string, args []kv) { f.lines = append(f.lines, format(verb, "", args, "")) }

// add adds one case; the name is unique in the file.
func (f *vecfile) add(verb, name string, args []kv, result string) {
	must(nameRE.MatchString(name), "bad case name %q", name)
	must(!f.seen[name], "case name twice: %s", name)
	f.seen[name] = true
	f.cases++
	f.lines = append(f.lines, format(verb, name, args, result))
}

// text is the file as written: the lines joined, ending with a line feed.
func (f *vecfile) text() string { return strings.Join(f.lines, "\n") + "\n" }

// must stops the generator with a message when a condition is false.
func must(ok bool, format string, a ...any) {
	if !ok {
		panic(fmt.Sprintf(format, a...))
	}
}
