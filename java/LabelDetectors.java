import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

import com.yahoo.labs.samoa.instances.Instance;
import moa.classifiers.core.driftdetection.ChangeDetector;
import moa.options.ClassOption;
import moa.streams.ArffFileStream;

/**
 * Feeds the class label of every instance of an ARFF stream to MOA's change detectors and writes where they fire.
 *
 * <p>In SingleClassifierDrift the detectors watch the classifier's error, and they only react when their input
 * goes up. Here they watch the label itself, with their default settings, twice: once with y (1 = "yes"), which
 * catches a rise of the rate of "yes", and once with 1 - y, which catches a fall.
 *
 * <p>Usage: {@code java -cp "classes:<moa>/lib/*" LabelDetectors <stream.arff> <out.csv>}
 *
 * <p>Output: CSV {@code detector,direction,row}, one line per detection; {@code row} is the 1-based position of
 * the instance in the stream, the same numbering as the stream index files.
 */
public class LabelDetectors {

    private static final String[] DETECTORS = {"ADWINChangeDetector", "DDM", "PageHinkleyDM"};

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("usage: LabelDetectors <stream.arff> <out.csv>");
            System.exit(2);
        }
        List<Double> labels = readLabels(args[0]);
        List<String> lines = new ArrayList<>();
        lines.add("detector,direction,row");
        for (String cli : DETECTORS) {
            for (String direction : new String[] {"rise", "fall"}) {
                ChangeDetector detector = (ChangeDetector) ClassOption.cliStringToObject(cli, ChangeDetector.class, null);
                detector.prepareForUse();
                int fired = 0;
                for (int i = 0; i < labels.size(); i++) {
                    double y = labels.get(i);
                    detector.input(direction.equals("rise") ? y : 1.0 - y);
                    if (detector.getChange()) {
                        lines.add(cli + "," + direction + "," + (i + 1));
                        fired++;
                    }
                }
                System.err.println(cli + " " + direction + ": " + fired + " changes");
            }
        }
        try (PrintWriter out = new PrintWriter(Files.newBufferedWriter(Paths.get(args[1])))) {
            lines.forEach(out::println);
        }
        System.err.println(labels.size() + " instances read from " + args[0]);
    }

    /** Class value (0 for the first label of the header, 1 for the second) of every instance, in stream order. */
    private static List<Double> readLabels(String arff) {
        ArffFileStream stream = new ArffFileStream(arff, -1);
        stream.prepareForUse();
        List<Double> labels = new ArrayList<>();
        while (stream.hasMoreInstances()) {
            Instance instance = stream.nextInstance().getData();
            labels.add(instance.classValue());
        }
        return labels;
    }
}
