import java.nio.file.Files
import java.nio.file.Path
import java.util.regex.Pattern

/** Validate the assignment table and resolve each sample's paired FASTQs. */
class PanelAssignments {
    static final List<String> PANELS = ['wes', 'wes_panel', 'lymphom', 'myeloid', 'b_lymphoid', 't_lymphoid', 'mrd', 'mrd_flt3', 'EGP']
    static final Map<String, String> ALIASES = ['b-ly': 'b_lymphoid', 't-ly': 't_lymphoid', 'flt3-itd': 'mrd_flt3', 'egp': 'EGP', 'reste_panel': 'EGP']

    static String panelName(String value, int line) {
        def name = value.trim().toLowerCase(Locale.ROOT)
        name = ALIASES.get(name, name)
        if (!(name in PANELS)) {
            throw new IllegalArgumentException("Unknown panel '${value}'${line > 0 ? ' on line ' + line : ''}. Supported panels: ${PANELS.join(', ')} (aliases: B-Ly, T-Ly, FLT3-ITD, reste_panel).")
        }
        return name
    }

    private static String headerKey(String name) {
        return name.toLowerCase(Locale.ROOT).replaceAll(/(?U)[\s_\p{Pd}\u2212]/, '')
    }

    private static boolean oneTypo(String left, String right) {
        if (left.size() > right.size()) return oneTypo(right, left)
        if (right.size() - left.size() > 1) return false

        int index = 0
        while (index < left.size() && left.charAt(index) == right.charAt(index)) index++
        if (left.size() < right.size()) return left.substring(index) == right.substring(index + 1)
        if (index == left.size()) return false
        return left.substring(index + 1) == right.substring(index + 1) ||
            (index + 1 < left.size() && left.charAt(index) == right.charAt(index + 1) &&
                left.charAt(index + 1) == right.charAt(index) && left.substring(index + 2) == right.substring(index + 2))
    }

    private static int columnIndex(List<String> labels, String column, Path table) {
        def keys = labels.collect { headerKey(it) }
        def expected = headerKey(column)
        def matches = keys.findIndexValues { it == expected }
        if (!matches) {
            matches = keys.findIndexValues { it && oneTypo(it, expected) }
        }
        if (matches.size() > 1) {
            def candidates = matches.collect { "'${labels[it as int]}'" }
            throw new IllegalArgumentException("${table}: ambiguous columns for ${column}: ${candidates.join(', ')}")
        }
        return matches ? matches[0] as int : -1
    }

    static Map<String, List<String>> read(Path table) {
        def lines = Files.readAllLines(table)
        if (!lines) {
            throw new IllegalArgumentException("Panel assignment file is empty: ${table}")
        }
        def headers = lines[0].replaceFirst('^\uFEFF', '').split('\t', -1).collect { it.trim() }
        int sampleColumn = columnIndex(headers, 'Sample_ID', table)
        int panelColumn = columnIndex(headers, 'Panel', table)
        if (sampleColumn < 0 || panelColumn < 0 || sampleColumn == panelColumn) {
            throw new IllegalArgumentException("Panel assignment file must have tab-separated Sample_ID and Panel columns: ${table}")
        }
        Map<String, String> assignments = [:]
        Map<String, List<String>> groups = [:]
        lines.eachWithIndex { row, index ->
            if (index > 0 && row.trim()) {
                def fields = row.split('\t', -1).collect { it.trim() }
                if (fields.size() != headers.size() || !fields[sampleColumn] || !fields[panelColumn]) {
                    throw new IllegalArgumentException("Invalid panel assignment on line ${index + 1}: expected non-empty Sample_ID and Panel fields.")
                }
                def sample = fields[sampleColumn]
                def panel = panelName(fields[panelColumn], index + 1)
                if (assignments.containsKey(sample) && assignments[sample] != panel) {
                    throw new IllegalArgumentException("Sample '${sample}' is assigned to multiple panels (line ${index + 1}).")
                }
                if (!assignments.containsKey(sample)) {
                    assignments[sample] = panel
                    if (!groups.containsKey(panel)) groups[panel] = []
                    groups[panel] << sample
                }
            }
        }
        if (!groups) {
            throw new IllegalArgumentException("Panel assignment file contains no samples: ${table}")
        }
        return groups
    }

    static Map<String, List<Path>> fastqs(Map<String, List<String>> groups, Path readsDir) {
        def samples = groups.values().flatten()
        Map<String, List<Path>> bySample = samples.collectEntries { [(it): []] }
        def stream = Files.walk(readsDir)
        try {
            stream.filter { Files.isRegularFile(it) }.sorted().forEach { path ->
                def name = path.fileName.toString()
                if (name ==~ /(?i).*\.(fastq|fq)(\.gz)?/) {
                    def matches = samples.findAll { sample ->
                        name.startsWith(sample + '_')
                    }
                    if (matches.size() > 1) {
                        throw new IllegalArgumentException("FASTQ '${name}' matches multiple sample IDs: ${matches.join(', ')}")
                    }
                    if (matches) bySample[matches[0]] << path
                }
            }
        } finally {
            stream.close()
        }
        bySample.each { sample, paths ->
            if (!paths) {
                throw new IllegalArgumentException("No FASTQs found for sample '${sample}' in ${readsDir}")
            }
            Map<String, Set<String>> pairs = [:]
            paths.each { path ->
                def suffix = path.fileName.toString().substring(sample.size())
                def matcher = Pattern.compile('_R([12])_').matcher(suffix)
                if (!matcher.find() || !(suffix ==~ /.*\.(fastq|fq)\.gz/)) {
                    throw new IllegalArgumentException("Unsupported FASTQ name '${path.fileName}': ngs_dna_align requires Sample_ID_*R1_*.fastq.gz / Sample_ID_*R2_*.fastq.gz (or .fq.gz).")
                }
                def mate = matcher.group(1)
                def key = suffix.substring(0, matcher.start(1)) + '?' + suffix.substring(matcher.end(1))
                if (!pairs.containsKey(key)) pairs[key] = [] as Set
                pairs[key] << mate
            }
            pairs.each { key, mates ->
                if (mates != (['1', '2'] as Set)) {
                    throw new IllegalArgumentException("Missing R1/R2 mate for sample '${sample}' (${key}).")
                }
            }
        }
        return groups.collectEntries { panel, ids ->
            def paths = ids.collectMany { bySample[it] }
            def duplicates = paths.groupBy { it.fileName.toString() }.findAll { name, matches -> matches.size() > 1 }
            if (duplicates) {
                throw new IllegalArgumentException("Duplicate FASTQ filenames in panel '${panel}': ${duplicates.keySet().join(', ')}. Use unique filenames before grouping.")
            }
            [(panel): paths]
        }
    }
}
