// Lists the public types and members of .NET assemblies as tab-separated lines, from metadata only.
//   T  full name  kind  base  interfaces  flags
//   C|M  name  s|i  return  parameters  flags      (C = constructor)
//   P  name  s|i  type  r|w|rw  parameters  flags
//   F  name  s|i  type  value  flags               (an enum value is F)
//   E  name  s|i  type  flags                      (event)
// Flags: o = obsolete, a = abstract. A parameter is "type name", with "ref ", "out ", "params " in front
// and "?" at the end when it is optional.
using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

class Names : ISignatureTypeProvider<string, object>
{
    public string GetPrimitiveType(PrimitiveTypeCode code) => "System." + code;
    public string GetTypeFromDefinition(MetadataReader r, TypeDefinitionHandle h, byte kind) => Full(r, h);
    public static string Full(MetadataReader r, TypeDefinitionHandle h)
    {
        var t = r.GetTypeDefinition(h);
        var name = Plain(r.GetString(t.Name));
        if (!t.GetDeclaringType().IsNil) return Full(r, t.GetDeclaringType()) + "." + name;
        var space = r.GetString(t.Namespace);
        return space.Length == 0 ? name : space + "." + name;
    }
    public string GetTypeFromReference(MetadataReader r, TypeReferenceHandle h, byte kind)
    {
        var t = r.GetTypeReference(h);
        var name = Plain(r.GetString(t.Name));
        if (t.ResolutionScope.Kind == HandleKind.TypeReference)
            return GetTypeFromReference(r, (TypeReferenceHandle)t.ResolutionScope, 0) + "." + name;
        var space = r.GetString(t.Namespace);
        return space.Length == 0 ? name : space + "." + name;
    }
    static string Plain(string name) { var i = name.IndexOf('`'); return i < 0 ? name : name.Substring(0, i); }
    public string GetTypeFromSpecification(MetadataReader r, object c, TypeSpecificationHandle h, byte kind) =>
        r.GetTypeSpecification(h).DecodeSignature(this, c);
    public string GetSZArrayType(string e) => e + "[]";
    public string GetArrayType(string e, ArrayShape s) => e + "[" + new string(',', s.Rank - 1) + "]";
    public string GetByReferenceType(string e) => "ref " + e;
    public string GetPointerType(string e) => e + "*";
    public string GetPinnedType(string e) => e;
    public string GetGenericInstantiation(string g, ImmutableArray<string> a) => g + "<" + string.Join(",", a) + ">";
    public string GetGenericMethodParameter(object c, int i) => "!!" + i;
    public string GetGenericTypeParameter(object c, int i) => "!" + i;
    public string GetModifiedType(string m, string e, bool required) => e;
    public string GetFunctionPointerType(MethodSignature<string> s) => "function*";
}

static class Program
{
    static readonly Names names = new Names();

    static string TypeName(MetadataReader r, EntityHandle h)
    {
        if (h.IsNil) return "";
        if (h.Kind == HandleKind.TypeDefinition) return Names.Full(r, (TypeDefinitionHandle)h);
        if (h.Kind == HandleKind.TypeReference) return names.GetTypeFromReference(r, (TypeReferenceHandle)h, 0);
        return names.GetTypeFromSpecification(r, null, (TypeSpecificationHandle)h, 0);
    }

    static bool Has(MetadataReader r, CustomAttributeHandleCollection attributes, string name)
    {
        foreach (var h in attributes)
        {
            var ctor = r.GetCustomAttribute(h).Constructor;
            var type = ctor.Kind == HandleKind.MemberReference
                ? TypeName(r, r.GetMemberReference((MemberReferenceHandle)ctor).Parent)
                : Names.Full(r, r.GetMethodDefinition((MethodDefinitionHandle)ctor).GetDeclaringType());
            if (type == name) return true;
        }
        return false;
    }

    static string Old(MetadataReader r, CustomAttributeHandleCollection a) => Has(r, a, "System.ObsoleteAttribute") ? "o" : "";

    static string Value(MetadataReader r, FieldDefinition f)
    {
        var h = f.GetDefaultValue();
        if (h.IsNil) return "";
        var c = r.GetConstant(h);
        var v = r.GetBlobReader(c.Value).ReadConstant(c.TypeCode);
        return v is string || v == null ? "" : Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
    }

    static bool Visible(MetadataReader r, TypeDefinition t)
    {
        var v = t.Attributes & TypeAttributes.VisibilityMask;
        if (v == TypeAttributes.Public) return true;
        return v == TypeAttributes.NestedPublic && Visible(r, r.GetTypeDefinition(t.GetDeclaringType()));
    }

    static bool IsPublic(MethodDefinition m) => (m.Attributes & MethodAttributes.MemberAccessMask) == MethodAttributes.Public;

    static string Parameters(MetadataReader r, MethodDefinition m, ImmutableArray<string> types)
    {
        var text = types.Select((t, i) => t + " p" + i).ToArray();
        foreach (var h in m.GetParameters())
        {
            var p = r.GetParameter(h);
            var i = p.SequenceNumber - 1;
            if (i < 0 || i >= types.Length) continue;
            var type = types[i];
            if (type.StartsWith("ref ") && (p.Attributes & ParameterAttributes.Out) != 0) type = "out " + type.Substring(4);
            if (Has(r, p.GetCustomAttributes(), "System.ParamArrayAttribute")) type = "params " + type;
            text[i] = type + " " + r.GetString(p.Name) + ((p.Attributes & ParameterAttributes.Optional) != 0 ? "?" : "");
        }
        return string.Join("; ", text);
    }

    static void Main(string[] args)
    {
        var lines = new List<string>();
        foreach (var path in args)
        {
            using var pe = new PEReader(File.OpenRead(path));
            var r = pe.GetMetadataReader();
            foreach (var h in r.TypeDefinitions)
            {
                var t = r.GetTypeDefinition(h);
                if (!Visible(r, t)) continue;
                var full = Names.Full(r, h);
                if (!full.StartsWith("Autodesk.")) continue;
                var parent = TypeName(r, t.BaseType);
                var kind = (t.Attributes & TypeAttributes.Interface) != 0 ? "interface" : parent == "System.Enum" ? "enum"
                    : parent == "System.ValueType" ? "struct" : parent == "System.MulticastDelegate" ? "delegate" : "class";
                var flags = Old(r, t.GetCustomAttributes()) + ((t.Attributes & TypeAttributes.Abstract) != 0 ? "a" : "");
                var faces = t.GetInterfaceImplementations().Select(i => TypeName(r, r.GetInterfaceImplementation(i).Interface));
                var block = new List<string>();
                foreach (var mh in t.GetMethods())
                {
                    var m = r.GetMethodDefinition(mh);
                    var name = r.GetString(m.Name);
                    if (!IsPublic(m) || name == ".cctor") continue;
                    if ((m.Attributes & MethodAttributes.SpecialName) != 0 && name != ".ctor" && !name.StartsWith("op_")) continue;
                    var s = m.DecodeSignature(names, null);
                    var how = (m.Attributes & MethodAttributes.Static) != 0 ? "s" : "i";
                    block.Add(string.Join("\t", name == ".ctor" ? "C" : "M", name, how, s.ReturnType,
                        Parameters(r, m, s.ParameterTypes), Old(r, m.GetCustomAttributes())));
                }
                foreach (var ph in t.GetProperties())
                {
                    var p = r.GetPropertyDefinition(ph);
                    var a = p.GetAccessors();
                    var get = !a.Getter.IsNil && IsPublic(r.GetMethodDefinition(a.Getter));
                    var set = !a.Setter.IsNil && IsPublic(r.GetMethodDefinition(a.Setter));
                    if (!get && !set) continue;
                    var one = r.GetMethodDefinition(get ? a.Getter : a.Setter);
                    var s = p.DecodeSignature(names, null);
                    block.Add(string.Join("\t", "P", r.GetString(p.Name),
                        (one.Attributes & MethodAttributes.Static) != 0 ? "s" : "i", s.ReturnType,
                        (get ? "r" : "") + (set ? "w" : ""), Parameters(r, one, s.ParameterTypes), Old(r, p.GetCustomAttributes())));
                }
                foreach (var fh in t.GetFields())
                {
                    var f = r.GetFieldDefinition(fh);
                    if ((f.Attributes & FieldAttributes.FieldAccessMask) != FieldAttributes.Public) continue;
                    if ((f.Attributes & FieldAttributes.SpecialName) != 0) continue;
                    block.Add(string.Join("\t", "F", r.GetString(f.Name), (f.Attributes & FieldAttributes.Static) != 0 ? "s" : "i",
                        f.DecodeSignature(names, null), Value(r, f), Old(r, f.GetCustomAttributes())));
                }
                foreach (var eh in t.GetEvents())
                {
                    var e = r.GetEventDefinition(eh);
                    var add = e.GetAccessors().Adder;
                    if (add.IsNil || !IsPublic(r.GetMethodDefinition(add))) continue;
                    block.Add(string.Join("\t", "E", r.GetString(e.Name),
                        (r.GetMethodDefinition(add).Attributes & MethodAttributes.Static) != 0 ? "s" : "i",
                        TypeName(r, e.Type), Old(r, e.GetCustomAttributes())));
                }
                block.Sort(string.CompareOrdinal);
                lines.Add(string.Join("\t", "T", full, kind, parent, string.Join(";", faces), flags) + "\n" + string.Join("\n", block));
            }
        }
        lines.Sort(string.CompareOrdinal);
        Console.Write(string.Join("\n", lines) + "\n");
    }
}
