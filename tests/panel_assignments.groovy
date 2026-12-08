import java.nio.file.Files

def root = Files.createTempDirectory('panel-assignments-test')
def table = root.resolve('panels.tsv')
def reads = Files.createDirectory(root.resolve('reads'))
def fails = { String message, Closure action ->
    try {
        action()
        assert false: "Expected failure containing '${message}'"
    } catch (IllegalArgumentException e) {
        assert e.message.contains(message): e.message
    }
}
try {
    assert PanelAssignments.panelName('MRD_FLT3', 0) == 'mrd_flt3'
    table.text = '\uFEFFPanel\tSample_ID\tNote\r\nB-Ly\t24-5352\tfirst\r\nEGP\t23-0510\tsecond\r\n\r\nb_lymphoid\t24-5352\tduplicate\r\n'
    def groups = PanelAssignments.read(table)
    assert groups == [b_lymphoid: ['24-5352'], EGP: ['23-0510']]
    ['24-5352', '23-0510', 'unlisted'].each { sample ->
        ['L001', 'L002'].each { lane ->
            ['1', '2'].each { mate -> reads.resolve("${sample}_S1_${lane}_R${mate}_001.fastq.gz").text = 'test' }
        }
    }
    def fastqs = PanelAssignments.fastqs(groups, reads)
    assert fastqs.b_lymphoid.size() == 4
    assert fastqs.EGP.size() == 4
    assert fastqs.b_lymphoid.every { it.fileName.toString().startsWith('24-5352_') }
    fails('No FASTQs found') { PanelAssignments.fastqs([wes_panel: ['24-535']], reads) }
    fails('matches multiple sample IDs') { PanelAssignments.fastqs([wes_panel: ['24-5352', '24-5352_S1']], reads) }
    def nested = Files.createDirectory(reads.resolve('nested'))
    def first = reads.resolve('23-0510_S1_L001_R1_001.fastq.gz')
    Files.move(first, nested.resolve(first.fileName))
    assert PanelAssignments.fastqs(groups, reads).EGP.size() == 4
    first.text = 'duplicate'
    fails('Duplicate FASTQ filenames') { PanelAssignments.fastqs(groups, reads) }
    Files.delete(first)
    def unsupported = reads.resolve('23-0510_R1.fastq')
    unsupported.text = 'test'
    fails('Unsupported FASTQ name') { PanelAssignments.fastqs(groups, reads) }
    Files.delete(unsupported)
    Files.delete(reads.resolve('24-5352_S1_L002_R2_001.fastq.gz'))
    fails('Missing R1/R2 mate') { PanelAssignments.fastqs(groups, reads) }
    [
        '': 'empty',
        'Sample_ID,Panel\na,B-Ly\n': 'tab-separated',
        'Sample_ID\tPanel\n': 'no samples',
        'Sample_ID\tPanel\na\t\n': 'non-empty',
        'Sample_ID\tPanel\na\tunknown\n': 'Unknown panel',
        'Sample_ID\tPanel\na\tB-Ly\na\tEGP\n': 'multiple panels',
        'Sample_ID\tPanel\tPanel\na\tB-Ly\tEGP\n': 'columns',
    ].each { contents, message ->
        table.text = contents
        fails(message) { PanelAssignments.read(table) }
    }
    println 'Panel assignment validation tests passed'
} finally {
    root.toFile().deleteDir()
}
