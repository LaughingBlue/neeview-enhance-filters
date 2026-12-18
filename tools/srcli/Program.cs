// srcli: command-line front end of NeeView.EnhanceFilters, for verifying effects outside NeeView.
//
//   srcli check --effects DIR [--effects DIR ...] [--cache DIR]
//       Parses and compiles every effect; prints one line per effect.
//
//   srcli run --effects DIR [...] --chain ID [ID ...] (--scale S | --size WxH) [--param NAME=VALUE ...] [--warp] [--cache DIR] IN.png OUT.png
//       Runs a chain of effects on an image. TARGET = input size * S (or WxH). A chain item is an
//       effect ID ("Anime4K/Anime4K_Upscale_CNN_x2_M") or a file name that is unique in the library.
//       If no layer runs, the input is written unchanged.
//       --param may be repeated. NAME=VALUE is applied to every layer in the chain whose effect declares
//       a parameter called NAME (an error if no layer declares it). Other parameters keep their defaults.

using NeeView.EnhanceFilters;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Media;
using System.Windows.Media.Imaging;

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            if (args.Length == 0) return Usage();
            var options = Options.Parse(args.Skip(1).ToArray());
            return args[0] switch
            {
                "check" => Check(options),
                "run" => Run(options),
                _ => Usage(),
            };
        }
        catch (FilterException ex)
        {
            Console.Error.WriteLine($"error: {ex.Message}");
            return 2;
        }
        catch (ArgumentException ex)
        {
            Console.Error.WriteLine($"error: {ex.Message}");
            return Usage();
        }
    }

    private static int Usage()
    {
        Console.Error.WriteLine("usage: srcli check --effects DIR [...] [--cache DIR]");
        Console.Error.WriteLine("       srcli run --effects DIR [...] --chain ID [...] (--scale S | --size WxH) [--param NAME=VALUE ...] [--warp] [--cache DIR] IN.png OUT.png");
        Console.Error.WriteLine("       --param NAME=VALUE sets a filter parameter on every layer that declares NAME (repeatable)");
        return 1;
    }

    // One library per --effects folder; an ID found in an earlier folder wins.
    private static List<FilterEntry> Scan(Options options)
    {
        if (options.Effects.Count == 0) throw new ArgumentException("--effects is required");
        return options.Effects.Select(folder => new FilterLibrary(folder))
            .SelectMany(library => library.Entries)
            .DistinctBy(entry => entry.Id, StringComparer.OrdinalIgnoreCase)
            .ToList();
    }

    private static int Check(Options options)
    {
        var entries = Scan(options);
        var compiler = new ShaderCompiler(options.Cache);
        int failures = 0;
        foreach (var entry in entries)
        {
            if (entry.Effect is null)
            {
                failures++;
                Console.WriteLine($"FAIL  {entry.Id}: {entry.Error}");
                continue;
            }
            var watch = Stopwatch.StartNew();
            try
            {
                foreach (var pass in entry.Effect.Passes)
                {
                    compiler.GetBytecode(FilterPassSource.Build(entry.Effect, pass), $"{entry.Path} (pass {pass.Number})");
                }
                Console.WriteLine($"ok    {entry.Id,-50} passes={entry.Effect.Passes.Count,3}  {watch.ElapsedMilliseconds,6} ms");
            }
            catch (FilterException ex)
            {
                failures++;
                Console.WriteLine($"FAIL  {entry.Id}:\n{ex.Message}");
            }
        }
        Console.WriteLine($"{entries.Count - failures} of {entries.Count} effects ok (compiled {compiler.CompiledCount}, from disk cache {compiler.DiskHitCount})");
        return failures == 0 ? 0 : 1;
    }

    private static int Run(Options options)
    {
        if (options.Positional.Count != 2) throw new ArgumentException("run needs IN.png and OUT.png");
        if (options.Chain.Count == 0) throw new ArgumentException("run needs --chain");

        var entries = Scan(options);
        var effects = options.Chain.Select(id => Resolve(entries, id)).ToList();
        foreach (var name in options.Params.Keys)
        {
            if (!effects.Any(effect => effect.Parameters.Any(p => p.Name == name)))
            {
                throw new ArgumentException($"no layer in the chain declares parameter '{name}'");
            }
        }
        var layers = effects.Select(effect =>
        {
            var values = new Dictionary<string, double>();
            foreach (var p in effect.Parameters)
            {
                if (options.Params.TryGetValue(p.Name, out var value)) values[p.Name] = value;
            }
            return new FilterLayer(effect, values);
        }).ToList();
        var image = Load(options.Positional[0]);

        int targetWidth, targetHeight;
        if (options.Size is { } size)
        {
            (targetWidth, targetHeight) = size;
        }
        else
        {
            var scale = options.Scale ?? throw new ArgumentException("run needs --scale or --size");
            targetWidth = (int)Math.Round(image.Width * scale);
            targetHeight = (int)Math.Round(image.Height * scale);
        }

        using var device = GpuDevice.Create(options.Warp);
        var compiler = new ShaderCompiler(options.Cache);
        using var runner = new FilterRunner(device, compiler);

        var prepare = Stopwatch.StartNew();
        foreach (var layer in layers) runner.Prepare(layer.Effect);
        prepare.Stop();

        var run = Stopwatch.StartNew();
        var result = runner.Run(image, targetWidth, targetHeight, layers);
        run.Stop();

        var output = result ?? image;
        Save(output, options.Positional[1]);
        Console.WriteLine($"{device.AdapterName}: {image.Width}x{image.Height} -> {output.Width}x{output.Height} (target {targetWidth}x{targetHeight}), " +
            $"{runner.LastPassCount} passes, prepare {prepare.ElapsedMilliseconds} ms (compiled {compiler.CompiledCount}, cached {compiler.DiskHitCount}), run {run.ElapsedMilliseconds} ms");
        return 0;
    }

    private static FilterEffect Resolve(List<FilterEntry> entries, string id)
    {
        var entry = entries.FirstOrDefault(e => string.Equals(e.Id, id, StringComparison.OrdinalIgnoreCase));
        if (entry is null)
        {
            var matches = entries.Where(e => string.Equals(Path.GetFileNameWithoutExtension(e.Path), id, StringComparison.OrdinalIgnoreCase)).ToList();
            if (matches.Count != 1) throw new FilterException(matches.Count == 0 ? $"effect '{id}' not found" : $"effect name '{id}' is ambiguous");
            entry = matches[0];
        }
        return entry.Effect ?? throw new FilterException($"{entry.Id}: {entry.Error}");
    }

    private static FilterImage Load(string path)
    {
        var decoder = BitmapDecoder.Create(new Uri(Path.GetFullPath(path)), BitmapCreateOptions.PreservePixelFormat | BitmapCreateOptions.IgnoreColorProfile, BitmapCacheOption.OnLoad);
        BitmapSource frame = decoder.Frames[0];
        var bgra = new FormatConvertedBitmap(frame, PixelFormats.Bgra32, null, 0);
        var pixels = new byte[bgra.PixelWidth * bgra.PixelHeight * 4];
        bgra.CopyPixels(pixels, bgra.PixelWidth * 4, 0);
        return new FilterImage(bgra.PixelWidth, bgra.PixelHeight, pixels);
    }

    private static void Save(FilterImage image, string path)
    {
        var bitmap = BitmapSource.Create(image.Width, image.Height, 96, 96, PixelFormats.Bgra32, null, image.Pixels, image.Stride);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path))!);
        using var stream = File.Create(path);
        encoder.Save(stream);
    }

    private sealed class Options
    {
        public List<string> Effects { get; } = new();
        public List<string> Chain { get; } = new();
        public List<string> Positional { get; } = new();
        public Dictionary<string, double> Params { get; } = new();
        public string? Cache { get; private set; }
        public double? Scale { get; private set; }
        public (int, int)? Size { get; private set; }
        public bool Warp { get; private set; }

        public static Options Parse(string[] args)
        {
            var options = new Options();
            for (int i = 0; i < args.Length; i++)
            {
                string Next() => i + 1 < args.Length ? args[++i] : throw new ArgumentException($"{args[i]} needs a value");
                switch (args[i])
                {
                    case "--effects":
                        options.Effects.Add(Next());
                        break;
                    case "--cache":
                        options.Cache = Next();
                        break;
                    case "--param":
                        var assignment = Next();
                        var eq = assignment.IndexOf('=');
                        if (eq <= 0) throw new ArgumentException($"--param expects NAME=VALUE, got '{assignment}'");
                        options.Params[assignment[..eq]] = double.Parse(assignment[(eq + 1)..], CultureInfo.InvariantCulture);
                        break;
                    case "--warp":
                        options.Warp = true;
                        break;
                    case "--scale":
                        options.Scale = ParseScale(Next());
                        break;
                    case "--size":
                        var parts = Next().Split('x');
                        options.Size = (int.Parse(parts[0], CultureInfo.InvariantCulture), int.Parse(parts[1], CultureInfo.InvariantCulture));
                        break;
                    case "--chain":
                        while (i + 1 < args.Length && !args[i + 1].StartsWith("--", StringComparison.Ordinal) && options.Chain.Count < 64 && !args[i + 1].EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                        {
                            options.Chain.Add(args[++i]);
                        }
                        break;
                    default:
                        if (args[i].StartsWith("--", StringComparison.Ordinal)) throw new ArgumentException($"unknown option {args[i]}");
                        options.Positional.Add(args[i]);
                        break;
                }
            }
            return options;
        }

        private static double ParseScale(string text)
        {
            var slash = text.IndexOf('/');
            return slash < 0
                ? double.Parse(text, CultureInfo.InvariantCulture)
                : double.Parse(text[..slash], CultureInfo.InvariantCulture) / double.Parse(text[(slash + 1)..], CultureInfo.InvariantCulture);
        }
    }
}
