using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System;
using System.IO;
using System.Text.RegularExpressions;
namespace GetCSharp.Main
{

    public class Program
    {
        static void pri()
        {
            string codeFilePath = "D:\\CSharp\\no_deleteourdata\\no_deleteourdata\\CrawlDataset\\custemdataset\\pattern-search\\Rabin-Karp\\1\\search.cs";
            string code = File.ReadAllText(codeFilePath);

            SyntaxTree syntaxTree = CSharpSyntaxTree.ParseText(code);
            var root = syntaxTree.GetRoot();

            foreach (var statement in root.DescendantNodes().OfType<StatementSyntax>())
            {
                int startLine = syntaxTree.GetLineSpan(statement.Span).StartLinePosition.Line + 1;
                Console.WriteLine($"Statement starting at line {startLine}: {statement}");
            }
        }
        public class Node
        {
            public List<Node> body { get; }
            public int id { get; }
            public List<Node> orelse { get; }
            public string category { get; }
            public string text { get; }
            public int lineno {  get; }

            // 构造函数
            public Node(int Lineno, int Id, string Category, List<Node> Body, List<Node> Orelse, string Text)
            {
                lineno = Lineno;
                body = Body;
                id = Id;
                orelse = Orelse;
                category = Category;
                text = Text;
            }
        }

        public static void GetSameFunAndFile(string filePath, string errorPath)
        {
            // 读取文件内容
            string code = File.ReadAllText(filePath);
            Console.WriteLine("\nfile path:" + filePath);
            // 使用SyntaxTree解析代码
            SyntaxTree syntaxTree = CSharpSyntaxTree.ParseText(code);
            var root = syntaxTree.GetCompilationUnitRoot();
            funcName = Path.GetFileName(filePath).Replace(".cs","").ToLower();
            //Console.WriteLine(code);
            // 保留main函数，删除其他成员
            findMethodNode(root);

            // 将修改后的语法树重新转换为字符串
            if(Method != null)
            {
                Console.WriteLine("" + Method.ToFullString());
                string newCode = "";
                string content = Method.ToFullString();
                // Console.WriteLine("" + content);
                newCode = $"Class {ToUpperFirstLetter(funcName)}{'{'}\n{content}\n{'}'}";
                // if(content.Count(c => c == '}') == 1){
                    
                //     newCode = $"Class {ToUpperFirstLetter(funcName)}{'{'}\n{content}\n{'}'}";
                // } else if(content.Count(c => c == '}') == 2){
                //     newCode = $"Class {ToUpperFirstLetter(funcName)}{'{'}\n{content}\n";
                // } else{
                //     newCode = $"Class {ToUpperFirstLetter(funcName)}{'{'}\n{content}\n{'}'}";
                // }
                
                // 写入文件
                File.WriteAllText(filePath, newCode);
            }
            else
            {
                using (StreamWriter writer = new StreamWriter(errorPath, true))
                {
                    writer.WriteLine(filePath); 
                }
                //using (StreamWriter writer = new StreamWriter(errorPath))
                //{
                //    //writer.WriteLine(filePath);
                //}
                Console.WriteLine(filePath + "  文件不符合标准，内部没有与函数相同的");
                File.Delete(filePath);
            }
            

        }
        static string ToUpperFirstLetter(string input)
        {
            if (string.IsNullOrEmpty(input))
            {
                return input;
            }

            char[] letters = input.ToCharArray();
            letters[0] = char.ToUpper(letters[0]);
            return new string(letters);
        }
        public static void FindErrorFile(string errorPath, string filePath)
        {
            if (Method is null)
            {

            }
        }
        static void Main()
        {
            //string dirPath = "D:\\CSharp\\no_deleteourdata\\no_deleteourdata";
            //string errorPath = Path.Combine(dirPath, "error.txt");
            //var allFiles = GetAllFiles(dirPath);
            //Console.WriteLine("all files:" + allFiles.Length);
            //if (File.Exists(errorPath)){
            //    File.Delete(errorPath);
            //}
            //foreach ( var file in allFiles)
            //{
            //    // 将和文件名不相同的method都删除
            //    GetSameFunAndFile(file, errorPath);
            //    funcName = null;
            //    Method = null;
            //}
            String filePath = "D:\\CSharp\\no_deleteourdata\\no_deleteourdata\\CrawlDataset\\custemdataset\\pattern-search\\Rabin-Karp\\1\\search.cs";
            // pri();
            // 处理文件中的method
            GetRoot(filePath);  
            Console.WriteLine();
        }
        static string[] GetAllFiles(string path)
        {
            var files = Directory.GetFiles(path, "*.cs");
            var subDirs = Directory.GetDirectories(path);

            foreach (string subDir in subDirs)
            {
                files = files.Concat(GetAllFiles(subDir)).ToArray();
            }

            return files;
        }
        private static SyntaxNode? methodNode;
        private static SyntaxNode? Method;
        private static string? funcName;
        public static Node GetRoot(string filePath)
        {
            string fileContent = "";
            try
            {
                fileContent = File.ReadAllText(filePath);
                // Console.WriteLine(fileContent); // 输出整个文件内容
            }
            catch (Exception ex)
            {
                Console.WriteLine("读取文件时出错：" + ex.Message);
            }
            string pattern = @"(/\*([^*]|[\r\n]|(\*+([^*/]|[\r\n])))*\*+/)|(//.*)";
            fileContent = Regex.Replace(fileContent, pattern, string.Empty, RegexOptions.Multiline);
            SyntaxTree syntaxTree = CSharpSyntaxTree.ParseText(fileContent);
            var root = syntaxTree.GetRoot() as CompilationUnitSyntax;
            funcName = Path.GetFileName(filePath).Replace(".cs", "").ToLower();
            findMethodNode(root);
            
            //dfs(Method);
            Node NODE = DFS(Method, fileContent, syntaxTree);
            return NODE;
        }
        static void dfs(SyntaxNode root)
        {
            Console.WriteLine("\nlen:" + root.ChildNodes().Count());
            Console.WriteLine("root:" + root.ToString());
            Console.WriteLine("type:" + root.GetType().Name);
            foreach (var child in root.ChildNodes())
            {
                Console.WriteLine("children: " + child.GetType().Name +"   " + child.ToString());
                //Console.WriteLine($"children text: {child.GetText().ToString().Replace(" ","")}");
            }
            Console.WriteLine();
            switch (root)
            {
                case UsingDirectiveSyntax:
                    break;
                case NamespaceDeclarationSyntax:
                    break;
                case CompilationUnitSyntax:
                case ClassDeclarationSyntax:
                    foreach (var childnode in root.ChildNodes())
                    {
                        dfs(childnode); // 递归调用 dfs 函数
                    }
                    break;
                case IfStatementSyntax:
                case WhileStatementSyntax:
                case ForStatementSyntax:
                case MethodDeclarationSyntax:
                case GlobalStatementSyntax:
                case LocalFunctionStatementSyntax:

                    Console.WriteLine($"nest: {root}");
                    foreach (var childnode in root.ChildNodes())
                    {
                        dfs(childnode); // 递归调用 dfs 函数
                    }
                    break;
                case ElseClauseSyntax:
                case BlockSyntax:
                    foreach (var childnode in root.ChildNodes())
                    {
                        dfs(childnode); // 递归调用 dfs 函数
                    }
                    break;
                case StatementSyntax:
                    break;
                default:
                    break;
            }
        }
        static Node DFS(SyntaxNode root, string fileContent, SyntaxTree syntaxTree)
        {
            List<Node> statements = new List<Node>();
            List<Node> orelseStatements = new List<Node>();
            //Console.WriteLine(root.ChildNodes().Count());
            int id = root.GetHashCode();
            //string category = Regex.Split(root.GetType().Name, @"(?<!^)(?=[A-Z])")[0];
            string category = root.GetType().Name;
            string text;
            int startLine = syntaxTree.GetLineSpan(root.Span).StartLinePosition.Line + 1;

            switch (root)
            {
                //case LocalFunctionStatementSyntax functionStatement:
                //    text = "";
                //    Console.WriteLine(functionStatement.ToString()); break;
                case IfStatementSyntax ifNode:
                    text = $"if({ifNode.Condition})"; break;
                case ForStatementSyntax forNode:
                    text = $"for({forNode.Declaration}; {forNode.Condition}; {forNode.Incrementors.First()})"; break;
                case ForEachStatementSyntax forEachNode:
                    text = $"foreach({forEachNode.Type} {forEachNode.Identifier} in {forEachNode.Expression})"; break;
                case WhileStatementSyntax whileNode:
                    text = $"while({whileNode.Condition})"; break;
                case MethodDeclarationSyntax methodDeclaration:
                    //Console.WriteLine(methodDeclaration.ToString());
                    text = $"def {methodDeclaration.Identifier}()"; break;
                case LocalFunctionStatementSyntax functionStatementSyntax:
                    //Console.WriteLine(functionStatementSyntax.ToString());
                    text = $"def {functionStatementSyntax.Identifier}()"; break;
                default:
                    text = root.GetText().ToString().Replace("\r\n","").Replace("{","").Replace("}","").Trim(); 
                    break;
            }
            foreach (var child in root.ChildNodes())
            {
                switch (child)
                {
                    case IfStatementSyntax:
                    case WhileStatementSyntax:
                    case ForStatementSyntax:
                    case MethodDeclarationSyntax:
                        statements.Add(DFS(child, fileContent, syntaxTree));
                        break;
                    case BlockSyntax:
                        foreach (var subStatement in child.ChildNodes())
                        {
                            statements.Add(DFS(subStatement, fileContent, syntaxTree));
                        }
                        break;
                    case StatementSyntax:
                        statements.Add(DFS(child, fileContent, syntaxTree));
                        break;
                    case ElseClauseSyntax:
                        foreach (var subStatement in child.ChildNodes())
                        {
                            if (subStatement is BlockSyntax)
                            {
                                foreach (var subStatement2 in subStatement.ChildNodes())
                                    orelseStatements.Add(DFS(subStatement2, fileContent, syntaxTree));
                            }
                            else
                            {
                                orelseStatements.Add(DFS(subStatement, fileContent, syntaxTree));
                            }                            
                        }
                        break;
                    default:
                        //Console.WriteLine("root type: " + child.GetType() + child.GetText()); 
                        break;
                }
            }
            Node node = new Node(startLine, id, category, statements, orelseStatements, text);
            return node;
        }
        static void findMethodNode(SyntaxNode node)
        {
            MethodDeclarationSyntax method = null;
            LocalFunctionStatementSyntax localFunction = null;
            foreach (var childnode in node.ChildNodes())
            {
                //Console.WriteLine("childnode:" + childnode.GetType() + ":" + childnode.GetText());
                if (childnode is MethodDeclarationSyntax)
                {
                    method = (MethodDeclarationSyntax)childnode;
                    //Console.WriteLine(funcName + ":" + method.Identifier.Text);
                    if (funcName == method.Identifier.Text.ToLower())
                    {
                        // 如果文件名与函数名相同，则Method不为null
                        Method = method;
                    }
                }
                else if (childnode is LocalFunctionStatementSyntax)
                {
                    localFunction = (LocalFunctionStatementSyntax)childnode;
                    if (funcName == localFunction.Identifier.Text.ToLower())
                    {
                        // 如果文件名与函数名相同，则Method不为null
                        Method = localFunction;
                    }
                }

                findMethodNode(childnode);
            }
        }
    }
}
