// Command updatesvec writes the vector files of the updates capability
// (updates/vectors/README.md): manifest.vec, rollout.vec and journal.vec.
// It uses only the Go standard library; the files are the committed ones
// byte for byte, and tools/check_updates_vectors.sh compares them.
package main

import (
	"encoding/hex"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

// main writes the three files into the folder of -out and prints their case counts.
func main() {
	out := flag.String("out", ".", "the folder that receives the three files")
	flag.Parse()
	for _, f := range []*vecfile{genManifest(), genRollout(), genJournal()} {
		if err := os.WriteFile(filepath.Join(*out, f.name), []byte(f.text()), 0o644); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		fmt.Printf("%s: %d cases\n", f.name, f.cases)
	}
}

// hexU is the upper-case hex of b, or - for no bytes.
func hexU(b []byte) string {
	if len(b) == 0 {
		return "-"
	}
	return strings.ToUpper(hex.EncodeToString(b))
}

// unhex decodes hex digits; it stops the generator on bad input.
func unhex(s string) []byte {
	b, err := hex.DecodeString(s)
	must(err == nil, "bad hex %q", s)
	return b
}

// num is the decimal text of any whole number.
func num[T ~int | ~uint8 | ~uint16 | ~uint32 | ~uint64](n T) string {
	return strconv.FormatUint(uint64(n), 10)
}

// flag01 is 1 for true and 0 for false.
func flag01(b bool) string {
	if b {
		return "1"
	}
	return "0"
}
