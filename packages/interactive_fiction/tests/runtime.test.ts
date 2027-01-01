import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { Runtime, VISITS, remaining, visitsOf, type Action } from "../src/engine/runtime.ts";
import { parseTwee, type Story } from "../src/engine/source.ts";

const mini = parseTwee(readFileSync(new URL("./fixtures/mini.twee", import.meta.url), "utf8"));

function story(passages: Record<string, string>, start = "Start"): Story {
  return {
    title: "t",
    start,
    format: "Harlowe",
    formatVersion: "3.3.9",
    stylesheet: "",
    passages: Object.entries(passages).map(([name, text]) => ({ name, tags: [], text })),
  };
}

function show(passages: Record<string, string>) {
  const rt = new Runtime(story(passages));
  const vars = rt.start();
  return { ...rt.visit(vars, "Start"), vars, rt };
}

describe("markup", () => {
  test("a newline is a line break, but not inside a collapsed block", () => {
    expect(show({ Start: "a\nb{\n c \n  d\n}" }).html).toBe("a<br>bc d");
  });

  test("a page lists the passages it displays, and not the ones its condition skips", () => {
    const passages = { Start: '(display:"A")(if: false)[(display:"B")]', A: '(display:"C")', B: "b", C: "c" };
    expect(show(passages).displayed).toEqual(["A", "C"]);
  });

  test("asterisks around text are emphasis, and one nothing closes is text", () => {
    expect(show({ Start: "*one* and **two**" }).html).toBe("<em>one</em> and <strong>two</strong>");
    expect(show({ Start: "(if:true)[*in a hook.*]\n>*Quoted*\n*Next*" }).html).toBe("<em>in a hook.</em><br>><em>Quoted</em><br><em>Next</em>");
    expect(show({ Start: "(if:true)[a *b] c* d" }).html).toBe("a *b c* d");
    expect(show({ Start: "* one\n* two" }).html).toBe("* one<br>* two");
  });

  test("text between backticks is printed as written, with no markup in it", () => {
    expect(show({ Start: "//`[a sound; steps]`// x" }).html).toBe("<i>[a sound; steps]</i> x");
    expect(show({ Start: "(if:true)[`]` ``a ` $b``]" }).html).toBe("] a ` $b");
    expect(show({ Start: "`(set:$n to 1)\n<b>`" }).html).toBe("(set:$n to 1)<br>&lt;b&gt;");
    expect(show({ Start: "a ` b" }).html).toBe("a ` b");
    expect(show({ Start: "``a` ''b''" }).html).toBe("``a` <b>b</b>");
  });

  test("(num:) turns a string into a number, and says so when it cannot", () => {
    expect(show({ Start: '(print:(num:"4") * 31 + 1)' }).html).toBe("125");
    expect(() => show({ Start: '(print:(num:"four"))' })).toThrow("cannot turn");
  });

  test("% is the remainder, worked out before a sum as * and / are", () => {
    expect(show({ Start: "(set:$n to 1 + 47 % 13)(print:$n) (print:(3 * 5 % 4) + 1)" }).html).toBe("9 4");
  });

  test("a backslash at the end or the start of a line joins the two, and any other is text", () => {
    expect(show({ Start: "a\\\nb\n\\c\\\n\\d" }).html).toBe("abcd");
    expect(show({ Start: "(if:false)[x]\\\n(else:)[y]\\\n\nz" }).html).toBe("y<br>z");
    expect(show({ Start: "a\\b \\ c" }).html).toBe("a\\b \\ c");
  });

  test("a collapsed block keeps the line breaks of what it displays or prints, as Harlowe does", () => {
    const html = show({ Start: '{\nx (display:"B") (print:"p1\np2")\ny\n}', B: "b1\nb2" }).html;
    expect(html).toBe("x b1<br>b2 p1<br>p2 y");
  });

  test("a bare hook shows its text without the brackets, as Harlowe does", () => {
    expect(show({ Start: "a [b ''c''] d" }).html).toBe("a b <b>c</b> d");
  });

  test("a lone bracket with no hook to close is plain text", () => {
    expect(show({ Start: "a [b" }).html).toBe("a [b");
  });

  test("bold, italic and raw HTML pass through", () => {
    expect(show({ Start: "''b'' //i// <span class=\"x\">s</span>" }).html).toBe(
      '<b>b</b> <i>i</i> <span class="x">s</span>',
    );
  });

  test("a bare variable prints escaped, inside raw HTML too", () => {
    expect(show({ Start: '(set:$c to "<A>")<h3>$c</h3>' }).html).toBe("<h3>&lt;A&gt;</h3>");
  });

  test("text-colour wraps its hook in the Harlowe colour", () => {
    expect(show({ Start: "(text-colour:navy)[G]" }).html).toBe('<tw-hook style="color:#1919e6">G</tw-hook>');
  });
});

describe("state", () => {
  test("startup passages run once before the first passage", () => {
    const rt = new Runtime(mini);
    expect(rt.start()).toMatchObject({ keys: 0, bag: [], code: "" });
  });

  test("`it` is the current value of the variable being set", () => {
    expect(show({ Start: "(set:$n to 1)(set:$n to it + 2)$n" }).html).toBe("3");
  });

  test("arrays concatenate with + and filter with find", () => {
    const { vars } = show({
      Start: '(set:$a to (a:"x","y") + (a:"z"))(set:$b to (find: _i where _i is not "y", ...$a))',
    });
    expect(vars.b).toEqual(["x", "z"]);
  });

  test("else and else-if follow the previous condition among siblings", () => {
    const src = "(set:$k to 2)(if:$k is 1)[one](else-if:$k is 2)[two](else:)[other]";
    expect(show({ Start: src }).html).toBe("two");
  });

  test("cond returns the first true branch, and a code hook renders as markup", () => {
    expect(show({ Start: "(cond: false, [no], true, [''yes''])" }).html).toBe("<b>yes</b>");
  });

  test("using an unset variable fails loudly instead of printing nothing", () => {
    expect(() => show({ Start: "$missing" })).toThrow(/not set/);
  });
});

describe("datamaps", () => {
  test("(dm:) builds a map read with 's, in macros and in prose", () => {
    const src = '(set:$e to (datamap:"cuchillo", "aceptado", "n", 2))(if:$e\'s cuchillo is "aceptado")[yes] $e\'s n';
    expect(show({ Start: src }).html).toBe("yes 2");
  });

  test("setting a key changes only that variable, as Harlowe copies maps on assignment", () => {
    const { vars } = show({ Start: '(set:$e to (dm:"k", "a"))(set:$f to $e)(set:$e\'s k to "b")' });
    expect(vars.e).toEqual({ kind: "datamap", entries: { k: "b" } });
    expect(vars.f).toEqual({ kind: "datamap", entries: { k: "a" } });
  });

  test("a key can be computed, it is the key's current value, and nested maps update in place", () => {
    const src = '(set:_k to "n")(set:$e to (dm:"n", 1, "in", (dm:"x", 0)))(set:$e\'s (_k) to it + 1)(set:$e\'s in\'s x to 5)';
    expect(show({ Start: src }).vars.e).toEqual({ kind: "datamap", entries: { n: 2, in: { kind: "datamap", entries: { x: 5 } } } });
  });

  test("is in, contains and equality work on map values and keys", () => {
    const src = '(set:$e to (dm:"k", "b"))(print: $e\'s k is in (a:"a", "b"))(print: $e contains "k")(print: $e is (dm:"k", "b"))';
    expect(show({ Start: src }).html).toBe("truetruetrue");
  });

  test("a missing key fails loudly", () => {
    expect(() => show({ Start: '(set:$e to (dm:"k", 1))(print: $e\'s nope)' })).toThrow(/no "nope"/);
  });

  test("a single-quoted string is still a string", () => {
    expect(show({ Start: "(print: 's x')" }).html).toBe("s x");
  });
});

describe("links and navigation", () => {
  test("print re-parses a string, so link arrays become clickable", () => {
    const r = show({ Start: "(set:$r to (a:'[[Go|B]]'))(for:each _o, ...$r)[(print:_o)]", B: "" });
    expect(r.actions).toEqual([{ kind: "link", label: "Go", target: "B" }]);
    expect(r.html).toContain('data-action="0"');
  });

  test("goto stops the passage and shows its target, keeping what was set before it", () => {
    const r = show({ Start: '(set:$x to 1)(goto:"B")never', B: "B$x" });
    expect(r.passage).toBe("B");
    expect(r.html).toBe("B1");
  });

  test("a (link:) runs its hook on click, and a goto inside it navigates", () => {
    const r = show({ Start: '(link:"Take")[(set:$t to true)(goto:"B")]', B: "" });
    const action = r.actions[0] as Extract<Action, { kind: "reveal" }>;
    const out = r.rt.reveal(r.vars, action);
    expect(out.goto).toBe("B");
    expect(r.vars.t).toBe(true);
  });

  test("display renders another passage inline with the same state", () => {
    expect(show({ Start: "(set:$n to 5)(display:\"P\")", P: "n=$n" }).html).toBe("n=5");
  });

  test("a header passage is rendered above every passage", () => {
    const rt = new Runtime(mini);
    const vars = rt.start();
    vars.keys = 2;
    expect(rt.visit(vars, "Door").html.startsWith('<div id="hud">Keys: 2</div>')).toBe(true);
  });

  test("an input is bound to its variable and shows its current value", () => {
    const r = show({ Start: '(set:$c to "KEY")(input: bind $c)' });
    expect(r.inputs).toEqual(["c"]);
    expect(r.html).toContain('data-bind="c" value="KEY"');
  });
});

/** The value `expr` gives, read back from a story variable. */
const value = (expr: string, before = "") => show({ Start: `${before}(set:$out to ${expr})` }).vars.out;

describe("numbers, arrays and strings", () => {
  test("an array minus an array drops every item it lists, as Harlowe does", () => {
    expect(show({ Start: '(set:$i to (a:"A","B","A","C"))(set:$i to it - (a:"A"))(print:$i)' }).html).toBe("B,C");
  });

  test("min and max take numbers, spread arrays included, and refuse anything else", () => {
    expect(value("(a:(min:3,1,2), (max:1,5), (min:...(a:4,2)), (max:-1,-2))")).toEqual([1, 5, 2, -1]);
    expect(() => value("(min:)")).toThrow(/\(min:\) needs at least one number/);
    expect(() => value('(max:"a",1)')).toThrow(/needs numbers/);
  });

  test("range counts up between its two numbers, whichever comes first", () => {
    expect(value("(range:1,3)")).toEqual([1, 2, 3]);
    expect(value("(range:2,1)")).toEqual([1, 2]);
    expect(value("(range:2,2)")).toEqual([2]);
    expect(value("(range:-1,1)")).toEqual([-1, 0, 1]);
    expect(() => value("(range:1.5,3)")).toThrow(/whole numbers/);
  });

  test("subarray takes positions from 1 or from the end, and never 0", () => {
    expect(value("(subarray:(a:1,2,3,4),2,3)")).toEqual([2, 3]);
    expect(value("(subarray:(a:1,2,3),-2,-1)")).toEqual([2, 3]);
    expect(value("(subarray:(a:1,2,3),3,1)")).toEqual([1, 2, 3]);
    expect(value("(subarray:(a:1,2,3),1,5)")).toEqual([1, 2, 3]);
    expect(value("(subarray:(a:1,2,3),2,-1)")).toEqual([2, 3]);
    expect(() => value("(subarray:(a:1,2,3),1,0)")).toThrow(/never 0/);
  });

  test("split keeps a piece before a leading separator and drops the one after a trailing separator, as Harlowe does", () => {
    expect(value('(split:"_","A_B")')).toEqual(["A", "B"]);
    expect(value('(splitted:"_","A_B_")')).toEqual(["A", "B"]);
    expect(value('(split:"_","_A")')).toEqual(["", "A"]);
    expect(value('(split:"_","A__B")')).toEqual(["A", "", "B"]);
    expect(value('(split:"_","_")')).toEqual([""]);
    expect(value('(split:"_","")')).toEqual([""]);
    expect(value('(split:"","abc")')).toEqual(["a", "b", "c"]);
    expect(value('(split:whitespace," a  b")')).toEqual(["", "a", "", "b"]);
  });

  test("joined puts its first string between the others", () => {
    expect(value('(joined:"_","a","b")')).toBe("a_b");
    expect(value('(joined:"_",...(a:"x","y","z"))')).toBe("x_y_z");
    expect(value('(joined:"_","a")')).toBe("a");
    expect(value('(joined:"_")')).toBe("");
    expect(() => value('(joined:"_","a",1)')).toThrow(/\(joined:\) needs strings/);
  });

  test("str-replaced replaces every match, the first n when given a number, and whitespace one character at a time", () => {
    expect(value('(str-replaced:"a","b","banana")')).toBe("bbnbnb");
    expect(value('(replaced:1,"a","b","banana")')).toBe("bbnana");
    expect(value('(str-replaced:whitespace,""," a b\tc ")')).toBe("abc");
    expect(value('(string-replaced:whitespace,"-","a  b")')).toBe("a--b");
    expect(value('(str-replaced:".","!","a.b")')).toBe("a!b");
  });

  test("folded starts from its first value and feeds each of the others to the lambda", () => {
    expect(value("(folded:_d making _t via _t + _d, 0, 1,2,3)")).toBe(6);
    expect(value('(folded:_d making _t via _t + _d, "s", "a", "b")')).toBe("sab");
    expect(value("(folded:_d via _t + _d making _t, 0, 1,2,3)")).toBe(6);
    expect(value("(folded:_d where _d > 1 making _t via _t + _d, 1, 1,2,3)")).toBe(6);
    expect(value("(folded:_d making _t via _t + _d, 5)")).toBe(5);
    expect(() => value("(folded:_d making _t via _t + _d)")).toThrow(/\(folded:\) needs at least one value/);
  });

  test("dm-names and dm-values list a map in Harlowe's order, numbers before letters and case ignored", () => {
    expect(value('(dm-names:(dm:"b",1,"a",2,"C",3))')).toEqual(["a", "b", "C"]);
    expect(value('(dm-values:(dm:"b",1,"a",2,"C",3))')).toEqual([2, 1, 3]);
    expect(value('(datanames:(dm:"10","x","9","y","a","z"))')).toEqual(["9", "10", "a"]);
    expect(value("(datavalues:(dm:))")).toEqual([]);
  });
});

describe("lambdas, types and positions", () => {
  test("where works without a temp variable: it and its name the item", () => {
    expect(value("(find: where it > 1, 1,2,3)")).toEqual([2, 3]);
    expect(value('(find: where its length > 1, "a","bb")')).toEqual(["bb"]);
    expect(value('(find: where its k is 2, (dm:"k",1), (dm:"k",2))')).toEqual([{ kind: "datamap", entries: { k: 2 } }]);
  });

  test("is a tells a value's type, and is not a its opposite", () => {
    const types = '(a:(dm:) is a datamap, 0 is a datamap, (a:) is an array, "x" is a string, 1 is a num, true is a boolean, 1 is not a string, (dm:) is a dm)';
    expect(value(types)).toEqual([true, false, true, true, true, true, true, true]);
    expect(() => value("1 is a gradient")).toThrow(/"is a gradient" is not supported/);
  });

  test("is a on a story variable never set answers as for Harlowe's 0, where any other read fails", () => {
    expect(show({ Start: "(print:$never is a datamap)(print:$never is not a datamap)(print:$never is a number)" }).html).toBe("falsetruetrue");
    expect(() => show({ Start: "(print:$never is 0)" })).toThrow(/\$never is not set/);
  });

  test("1stto2ndlast reads a run of an array or a string", () => {
    expect(value("(a:$s's 1stto2ndlast, $s's 2ndtolast, (a:1,2,3)'s 1stto2nd)", '(set:$s to "abcd")')).toEqual(["abc", "bcd", [1, 2]]);
    expect(() => value("\"a\"'s 1stto2ndlast")).toThrow(/no item 2ndlast/);
  });

  test("1st, 2ndlast, last and length read arrays and strings", () => {
    expect(value('(a:$l\'s 1st, $l\'s 2nd, $l\'s last, $l\'s 2ndlast, $l\'s length, $l\'s (-1), "abc"\'s length, "abc"\'s 1st, "abc"\'s last)', "(set:$l to (a:1,2,3))")).toEqual(
      [1, 2, 3, 2, 3, 3, 3, "a", "c"],
    );
    expect(() => value("(a:1)'s 2ndlast")).toThrow(/no item 2ndlast/);
    expect(() => value("(a:)'s 1st")).toThrow(/no item 1st/);
    expect(show({ Start: "(set:$l to (a:1,2,3))(set:$l's last to 9)(set:$l's 1st to it + 1)" }).vars.l).toEqual([2, 2, 9]);
  });

  test("adding two datamaps gives one map where the right side wins", () => {
    expect(value('(dm:"a",1) + (dm:"a",2,"b",3)')).toEqual({ kind: "datamap", entries: { a: 2, b: 3 } });
  });

  test("a temp variable set in a (for:) hook changes the one outside, and one first set in a hook stays there", () => {
    expect(show({ Start: "(set:_o to (a:))(for:each _k, ...(a:1,2))[(set:_o to it + (a:_k))](print:_o)" }).html).toBe("1,2");
    expect(show({ Start: "(set:_s to 0)(for:each _a, 1,2)[(for:each _b, 10,20)[(set:_s to it + _a * _b)]](print:_s)" }).html).toBe("90");
    expect(show({ Start: "(set:_n to 1)(if:true)[(set:_n to 2)](print:_n)" }).html).toBe("2");
    expect(() => show({ Start: "(if:true)[(set:_a to 1)](print:_a)" })).toThrow(/_a is not set/);
  });

  test("a displayed passage reads and sets its caller's temp variables, and keeps its own", () => {
    expect(show({ Start: '(set:_h to 3)(display:"A")(print:_h)', A: "h=_h (set:_h to 4)" }).html).toBe("h=3 4");
    expect(() => show({ Start: '(display:"A")(print:_z)', A: "(set:_z to 4)" })).toThrow(/_z is not set/);
  });

  test("a (link:) hook keeps the temp variables of where it was written", () => {
    const r = show({ Start: '(for:each _k, 1,2)[(link:"L" + (str:_k))[k=_k]]' });
    expect(r.rt.reveal(r.vars, r.actions[1] as Extract<Action, { kind: "reveal" }>).html).toBe("k=2");
  });
});

describe("passages", () => {
  const tagged = (passages: Record<string, [tags: string[], text: string]>): Story => ({
    ...story({}),
    passages: Object.entries(passages).map(([name, [tags, text]]) => ({ name, tags, text })),
  });
  const first = (s: Story) => {
    const rt = new Runtime(s);
    const vars = rt.start();
    return { ...rt.visit(vars, "Start"), vars, rt };
  };

  test("(passages:) lists every passage as a datamap of name, source and tags, sorted by name, and filters with where", () => {
    const s = tagged({
      Start: [[], '(set:$all to (passages:))(set:$t1 to (passages: where its tags contains "t1"))(set:$named to (passages: _p where _p\'s name contains "1"))'],
      b: [["t1"], "x"],
      "10": [[], ""],
      "9": [["t1", "t2"], "y"],
      _a: [[], ""],
    });
    const { vars } = first(s);
    expect((vars.all as { entries: { name: string } }[]).map((p) => p.entries.name)).toEqual(["9", "10", "_a", "b", "Start"]);
    expect(vars.t1).toEqual([
      { kind: "datamap", entries: { name: "9", source: "y", tags: ["t1", "t2"] } },
      { kind: "datamap", entries: { name: "b", source: "x", tags: ["t1"] } },
    ]);
    expect((vars.named as unknown[]).length).toBe(1);
  });

  test("(passage:) is the passage being visited, also inside a header, a displayed passage or a clicked link", () => {
    const s = tagged({
      Start: [["room"], '(display:"Shown")(link:"L")[(set:$clicked to (passage:)\'s name)]'],
      Shown: [[], "(print:(passage:)'s name)"],
      Head: [["header"], "(print:(passage:)'s tags contains \"header\")(print:(passage:)'s tags)|"],
    });
    const r = first(s);
    expect(r.html).toContain("falseroom|Start");
    r.rt.reveal(r.vars, r.actions[0] as Extract<Action, { kind: "reveal" }>);
    expect(r.vars.clicked).toBe("Start");
  });

  test("(passage:) with a name gives that passage, and a name the story does not have fails loudly", () => {
    expect(show({ Start: '(print:(passage:"B")\'s source)', B: "text of b" }).html).toBe("text of b");
    expect(() => show({ Start: '(print:(passage:"nope")\'s name)' })).toThrow(/no passage named "nope"/);
  });
});

describe("commands", () => {
  test("verbatim-print shows a string as written, where print would read _word as a temp variable", () => {
    expect(show({ Start: "(verbatim-print:\"A _B ''b'' [[X]] <i>\")" }).html).toBe("A _B ''b'' [[X]] &lt;i&gt;");
    expect(show({ Start: '(v6m-print:(a:1,2))(verbatim-print:"a\nb")' }).html).toBe("1,2a<br>b");
    expect(() => show({ Start: '(print:"A _B")' })).toThrow(/_B is not set/);
  });

  test("link-goto is a link to a passage, with its label or the passage name", () => {
    const r = show({ Start: '(link-goto:"\'\'Go\'\'","B")(link-goto:"B")', B: "" });
    expect(r.actions).toEqual([
      { kind: "link", label: "''Go''", target: "B" },
      { kind: "link", label: "B", target: "B" },
    ]);
    expect(r.html).toContain("<b>Go</b>");
  });

  test("restart inside a clicked link asks for the story to start over, and anywhere else is refused", () => {
    const r = show({ Start: '(set:$n to 7)(link:"Again")[(restart:)]' });
    const out = r.rt.reveal(r.vars, r.actions[0] as Extract<Action, { kind: "reveal" }>);
    expect(out).toEqual({ html: "", actions: [], inputs: [], restart: true });
    expect(() => show({ Start: "(reload:)" })).toThrow(/\(restart:\) is supported only inside a \(link:\)/);
  });

  test("a footer passage is rendered below every passage", () => {
    const s: Story = {
      ...story({}),
      passages: [
        { name: "Start", tags: [], text: "body" },
        { name: "Foot", tags: ["footer"], text: "|foot (print:(passage:)'s name)" },
        { name: "Head", tags: ["header"], text: "head|" },
      ],
    };
    const rt = new Runtime(s);
    expect(rt.visit(rt.start(), "Start").html).toBe("head|body|foot Start");
  });

  test("several startup, header or footer passages run in order of name, as in Harlowe, not of the source", () => {
    const s: Story = {
      ...story({}),
      passages: [
        { name: "Start", tags: [], text: "$x" },
        { name: "Zeta", tags: ["footer", "startup"], text: "(set:$x to it + 1)z" },
        { name: "Alfa", tags: ["footer", "startup"], text: "(set:$x to 1)a" },
        { name: "Top", tags: ["header"], text: "t" },
        { name: "Above", tags: ["header"], text: "A" },
      ],
    };
    const rt = new Runtime(s);
    expect(rt.visit(rt.start(), "Start").html).toBe("At2az");
  });
});

describe("visits", () => {
  const passages = {
    Start: "(if: visits is 1)[first](else:)[again (print: visit)] [[Hub]]",
    Hub: "[[Start]] [[Shows]]",
    Shows: '(display:"Frag") [[Computed]]',
    Computed: '(display:"Fr" + "ag")',
    Frag: "(print: visits)",
  };

  test("a passage counts its visits, this one included, and keeps the count in the state", () => {
    const rt = new Runtime(story(passages));
    const vars = rt.start();
    expect(rt.visit(vars, "Start").html).toContain("first");
    rt.visit(vars, "Hub");
    expect(rt.visit(vars, "Start").html).toContain("again 2");
    expect(visitsOf(vars, "Start")).toBe(2);
  });

  test("rendering again from the state before the passage gives the same count, as resume and undo do", () => {
    const rt = new Runtime(story(passages));
    const entry = rt.start();
    const once = rt.visit(structuredClone(entry), "Start").html;
    expect(rt.visit(structuredClone(entry), "Start").html).toBe(once);
    expect(entry[VISITS]).toBeUndefined();
  });

  test("passages that never read visits are not counted", () => {
    const rt = new Runtime(story(passages));
    const vars = rt.start();
    rt.visit(vars, "Hub");
    expect(visitsOf(vars, "Hub")).toBe(0);
  });

  test("a passage that displays by name one reading visits is counted, through any number of displays", () => {
    const rt = new Runtime(story({ ...passages, Outer: '(display:"Shows")' }));
    const vars = rt.start();
    rt.visit(vars, "Shows");
    expect(rt.visit(vars, "Shows").html).toContain("2");
    expect(rt.visit(vars, "Outer").html).toContain("1");
  });

  test("visits read through a passage displayed by a computed name, for a passage not counted, is an error and not a wrong number", () => {
    const rt = new Runtime(story(passages));
    expect(() => rt.visit(rt.start(), "Computed")).toThrow(/Computed/);
  });

  test("a (link:) hook reads the visits of the passage it is on", () => {
    const rt = new Runtime(story({ Start: '(link:"go")[(print: visits)]' }));
    const vars = rt.start();
    const page = rt.visit(vars, "Start");
    expect(rt.reveal(vars, page.actions[0] as Extract<Action, { kind: "reveal" }>).html).toBe("1");
  });
});

describe("named hooks", () => {
  type Reveal = Extract<Action, { kind: "reveal" }>;

  test("a named hook shows what it holds without its name, also after a condition", () => {
    expect(show({ Start: "|a>[x]" }).html).toBe('<tw-hook name="a">x</tw-hook>');
    expect(show({ Start: "(if: true)|a>[x](else:)|a>[y]" }).html).toBe('<tw-hook name="a">x</tw-hook>');
    expect(show({ Start: "(if: false)|a>[x]z" }).html).toBe("z");
    expect(show({ Start: "a|b [c]" }).html).toBe("a|b c");
  });

  test("the forms of a name the reader does not read are refused, not printed", () => {
    for (const text of ["|a)[x]", "[x]<a|", "[x](a|", "(if:true)[x]<a|", '(link:"go")|a>[x]', "|a>[x"]) expect(() => show({ Start: text }), text).toThrow(/hook/);
  });

  test("replace empties every hook of that name written before it, and takes their choices off the page", () => {
    const page = show({ Start: "|my-ways>[[[A]]](if:true)|ways>[[[B]]] [[C]] |ways>[[[D]]](replace:?WAYS)[] |ways>[[[E]]]", A: "", B: "", C: "", D: "", E: "" });
    expect(page.actions.map((a) => a.label)).toEqual(["A", "C", "E"]);
    expect([...page.html.matchAll(/data-action="(\d+)" data-choice="(\w)"/g)].map((m) => m[1] + m[2])).toEqual(["0A", "1C", "2E"]);
  });

  test("a clicked hook says which hooks of the page it emptied, and keeps what it shows itself", () => {
    const page = show({ Start: '|ways>[[[A]]](link:"go")[(replace:?ways)[](link:"on")[(goto:"A")]]', A: "" });
    const out = page.rt.reveal(page.vars, page.actions[1] as Reveal);
    expect(out.emptied).toEqual(["ways"]);
    expect(out.actions.map((a) => a.label)).toEqual(["on"]);
    expect(remaining(page.actions, out.emptied).map((a) => a.label)).toEqual(["go"]);
  });

  test("replacing with something, or a hook from inside it, is refused", () => {
    expect(() => show({ Start: "|a>[x](replace:?a)[y]" })).toThrow(/only to empty/);
    expect(() => show({ Start: "|a>[x(replace:?a)[]]" })).toThrow(/inside/);
    const page = show({ Start: '|a>[(link:"go")[(replace:?a)[]]]' });
    expect(() => page.rt.reveal(page.vars, page.actions[0] as Reveal)).toThrow(/inside/);
  });
});

test("count tells how often values are in an array, or strings in a string", () => {
  expect(show({ Start: '(print:(count:(a:1,2,1,"1"),1)) (print:(count:(a:1,2,1),1,2)) (print:(count:"banana","an"))' }).html).toBe("2 3 2");
  expect(show({ Start: '(print:(count:(dm-values:(dm:"x","p","y","q","z","p")),"p"))' }).html).toBe("2");
  expect(() => show({ Start: "(print:(count:(dm:1,2),1))" })).toThrow(/array or a string/);
  expect(() => show({ Start: "(print:(count:(a:1)))" })).toThrow(/count/);
});
