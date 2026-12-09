import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Locale;

import com.yahoo.labs.samoa.instances.Instance;
import moa.cluster.Cluster;
import moa.cluster.Clustering;
import moa.cluster.SphereCluster;
import moa.clusterers.Clusterer;
import moa.options.ClassOption;
import moa.streams.ArffFileStream;

/**
 * Trains a MOA clusterer on a stream of coordinates and dumps its micro-clusters every N instances.
 *
 * <p>EvaluateClustering only reports metrics, so this class uses the MOA API to keep the micro-clusters themselves
 * (centre, radius and weight) at regular points of the stream, to follow the hotspots over time.
 *
 * <p>Each instance loses the class attribute before training, as MOA's BatchCmd (behind EvaluateClustering) does:
 * otherwise the constant class counts as a third dimension, and CluStream's radius shrinks to 2/3.
 *
 * <p>Usage: {@code java -cp "classes:<moa>/lib/*" HotspotSnapshots <stream.arff> "<clusterer cli>" <every> <out.csv>},
 * for instance {@code "denstream.WithDBSCAN -e 0.3"}. The class must be the last attribute.
 *
 * <p>Output: CSV {@code snapshot,instances,cluster,x_km,y_km,radius_km,weight}, one line per micro-cluster;
 * {@code snapshot} counts from 1, {@code instances} is how many instances the clusterer has seen and
 * {@code cluster} is the position of the micro-cluster in that snapshot (MOA keeps no id between snapshots).
 * A snapshot without micro-clusters, such as DenStream's before its initial points, writes no line.
 */
public class HotspotSnapshots {

    public static void main(String[] args) throws Exception {
        if (args.length != 4) {
            System.err.println("usage: HotspotSnapshots <stream.arff> \"<clusterer cli>\" <every> <out.csv>");
            System.exit(2);
        }
        String arff = args[0];
        String cli = args[1];
        int every = Integer.parseInt(args[2]);

        Clusterer clusterer = (Clusterer) ClassOption.cliStringToObject(cli, Clusterer.class, null);
        clusterer.prepareForUse();
        ArffFileStream stream = new ArffFileStream(arff, -1);
        stream.prepareForUse();

        long instances = 0;
        int snapshot = 0;
        long rows = 0;
        try (PrintWriter out = new PrintWriter(Files.newBufferedWriter(Paths.get(args[3])))) {
            out.println("snapshot,instances,cluster,x_km,y_km,radius_km,weight");
            while (stream.hasMoreInstances()) {
                Instance next = stream.nextInstance().getData();
                Instance coordinates = next.copy();
                coordinates.deleteAttributeAt(next.classIndex());
                clusterer.trainOnInstance(coordinates);
                instances++;
                if (instances % every != 0) {
                    continue;
                }
                snapshot++;
                Clustering micro = clusterer.getMicroClusteringResult();
                for (int i = 0; i < micro.size(); i++) {
                    Cluster cluster = micro.get(i);
                    double[] centre = cluster.getCenter();
                    if (centre.length != 2) {
                        throw new IllegalStateException("expected 2 coordinates per centre, got " + centre.length);
                    }
                    double radius = cluster instanceof SphereCluster sphere ? sphere.getRadius() : Double.NaN;
                    out.printf(Locale.ROOT, "%d,%d,%d,%.4f,%.4f,%.4f,%.4f%n",
                            snapshot, instances, i, centre[0], centre[1], radius, cluster.getWeight());
                    rows++;
                }
            }
        }
        System.err.println(cli + ": " + instances + " instances, " + snapshot + " snapshots, " + rows
                + " micro-clusters written to " + args[3]);
    }
}
