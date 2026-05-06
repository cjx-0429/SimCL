package JavaParse;

import java.io.*;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.*;


import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.parser.JSONToken;
import org.eclipse.core.internal.preferences.PreferenceServiceRegistryHelper;
import org.eclipse.jdt.core.dom.Statement;
import pe.MethodInfo;
import pe.ProgramElementInfo;
import pe.StatementInfo;
import ast.ASTVisitor;
import org.eclipse.jdt.core.dom.CompilationUnit;

import javax.swing.plaf.nimbus.State;

class Node{
    public Object statement;
    public int id;
    public Node returnNode;
    public String text;
    public List<StatementInfo> succStatements;
    public String category;
    public StatementInfo nextStatement;
    public StatementInfo nearestCirculationStatement;
    public StatementInfo nearestIfNextStatement;
    public int lineno;

    Node(StatementInfo statement, int Id, String text, String category, int Lineno){
        this.statement = statement;
        this.id = Id;
        this.text = text;
        this.lineno = Lineno;
        this.category = category;
        this.succStatements = new ArrayList<>();
        this.nextStatement = null;
        this.nearestCirculationStatement = null;
        this.nearestIfNextStatement = null;
    }
    Node(MethodInfo statement, int Id, String text, String category, int Lineno){
        this.statement = statement;
        this.id = Id;
        this.text = text;
        this.category = category;
        this.lineno = Lineno;
        this.succStatements = new ArrayList<>();
        this.nextStatement = null;
        this.nearestCirculationStatement = null;
        this.nearestIfNextStatement = null;
    }

}
public class FileToJson {
//    private static String dirName = "/media/zhang/sysu/CodeSimilarity/First_dataset/test/no_delete(ourdata)/";
    private static String dirName = "/media/zhang/sysu/CodeSimilarity/SimCL/finaldataset/no_similar/";

    public  static  void main(String[] args) throws IOException {
        long startTime = System.currentTimeMillis();
        generateJson(dirName);
        long endTime = System.currentTimeMillis();
        long totalTime = endTime - startTime;
        System.out.println("total time:" + totalTime);
    }



    public static void generateJson(String dirPath) throws IOException {
        // 与 Main 传入路径一致，供 error_java.txt 等使用
        dirName = dirPath.endsWith(File.separator) ? dirPath : dirPath + File.separator;
        List<String> filePaths = new ArrayList<>();
        Files.walk(Paths.get(dirPath))
                .filter(Files::isRegularFile)
                .forEach(file -> filePaths.add(file.toString()));

        readFilePath(filePaths);
//        return filePaths;
    }
    private static void readFilePath(List<String> filePaths) throws IOException {
        for(String filePath : filePaths){
            if(filePath.endsWith(".java")){
                File file = new File(filePath);
                processFile(file);

            }
        }
    }
    public static void writeJson(String jsonPath, Map<String, Object> inMap, boolean flag) {
        // Map数据转化为Json，再转换为String
//		String data = new JSONObject(inMap).toString();
//        jsonPath = jsonPath.replace(".java",".txt");
//        File jsonFile = new File(jsonPath);
        // 将对象转换为 JSON 字符串
        String json = JSON.toJSONString(inMap);

        // 将 JSON 字符串写入文件
        try (FileWriter writer = new FileWriter(jsonPath)) {
            writer.write(json);
        } catch (IOException e) {
            e.printStackTrace();
        }

    }
    public static void processFile(File filePath) throws IOException {
        try {
//			处理的文件
            String path = String.valueOf(filePath);
            String pathName = filePath.getName().split("\\.")[0];
            String dotPath = path.replaceAll(filePath.getName(),"");
            String dotFile = dotPath + pathName + "_java.dot";
//			String mapFile = dotPath + pathName + "_java.json";
//			输入函数入口
            final File target = new File(path);
            if (!target.exists()) {
                System.err.println("specified directory or file does not exist: " + path);
                return;
            }
            final List<File> files = getFiles(target);

            final List<MethodInfo> methods = new ArrayList<MethodInfo>();
            for (final File file : files) {
                final CompilationUnit unit = ASTVisitor.createAST(file);
                final ASTVisitor visitor = new ASTVisitor(
                        file.getAbsolutePath(), unit, methods);
                unit.accept(visitor);
            }

            if (methods.isEmpty()) {
                return;
            }
            generateRoot(methods.get(0), path);

        } catch (Exception e) {
            System.err.println(e.getMessage());
            try {
                String error_file = dirName + "error_java.txt";
                final BufferedWriter writer = new BufferedWriter(new FileWriter(error_file, true));
                writer.write(String.valueOf(filePath) + "\n");
                writer.close();
            } catch (IOException ignored) {
            }
        }
    }
    public static boolean isContinue(StatementInfo statement){
        return String.valueOf((statement.getCategory())).equals("Continue");
    }
    public static boolean isBreak(StatementInfo statement){
        return String.valueOf(statement.getCategory()).equals("Break");
    }
    public static boolean isExit(StatementInfo statement){
//        if(statement.getText().split("\n")[0].replace("{", "").contains("exit(")){
        if(getText(statement).contains("exit(")){
            return true;
        } else{
            return false;
        }
//        return statement.getText().contains("exit(");
    }
    public static int findMatchingBracket(StatementInfo statement) {
        String s = statement.getText();
        String category = String.valueOf(statement.getCategory());
        if(category.equals("For") || category.equals("While") || category.equals("If") || category.equals("Foreach")){
            Stack<Character> stack = new Stack<>();
            for (int i = 0; i < s.length(); i++) {
                char c = s.charAt(i);
                if (c == '(') {
                    stack.push(c);
                } else if (c == ')') {
                    if (stack.isEmpty()) {
                        // 没有左括号与当前右括号匹配
                        return 0;
                    } else {
                        stack.pop();
                        if (stack.isEmpty()) {
                            // 找到第一个左括号对应的右括号
                            return i;
                        }
                    }
                }
            }
        } else{
            return s.length() - 1;
        }

        // 没有找到任何右括号
        return 0;
    }
    public static String getText(StatementInfo statement){
        int mathchedBracketIndex = findMatchingBracket(statement);
        return statement.getText().substring(0, mathchedBracketIndex + 1);
    }
    public static Node generateNode(int i, Node root, String flag) {
        List<StatementInfo>  statements = new ArrayList<>();
        if(root.statement instanceof MethodInfo){
            statements = ((MethodInfo)root.statement).getStatements();
        } else{
            statements = ((StatementInfo)root.statement).getStatements();
        }
        if (statements.isEmpty()) {
            ;
        } else {
            if (flag.equals("else")) {
                statements = ((StatementInfo)root.statement).getElseStatements();
            }
        }
        StatementInfo statement = statements.get(i);
        int length = statements.size();
        int lineno = statement.startLine;
        int id =(getText(statement) + lineno).hashCode();
        String text = getText(statement);
        String category = String.valueOf(statement.getCategory());
        Node node = new Node(statement, id, text, category, lineno);

        if (length == 1) {
            node.nextStatement = null;
        } else {
            if (i < length - 1) {
                node.nextStatement = statements.get(i + 1);
            } else {
                node.nextStatement = null;
            }
        }

        if (node.category.equals("For") || node.category.equals("While") || node.category.equals("Foreach")) {
            node.nearestCirculationStatement = (StatementInfo)node.statement;
        } else {
            node.nearestCirculationStatement = root.nearestCirculationStatement;
        }

        if (node.category.equals("If")) {
            if (node.nextStatement != null) {
                node.nearestIfNextStatement = node.nextStatement;
            } else {
                node.nearestIfNextStatement = root.nearestIfNextStatement;
            }
        } else{
            node.nearestIfNextStatement = root.nearestIfNextStatement;
        }
        // 当前节点内部还有语句
        if(!statement.getStatements().isEmpty()){
            List<StatementInfo> subStatements = statement.getStatements();
            if (isContinue(subStatements.get(0)) || isBreak(subStatements.get(0))){
                node.succStatements.add(node.nearestCirculationStatement);
            } else if (isExit(subStatements.get(0))) {
                node.succStatements.add(null);
            } else{
                node.succStatements.add(subStatements.get(0));
            }
        } else{ // 节点内部无语句
            if(node.nextStatement != null){
                if(isBreak(node.nextStatement) || isContinue(node.nextStatement)){
                    node.succStatements.add(node.nearestCirculationStatement);
                } else if (isExit(node.nextStatement)) {
                    node.succStatements.add(null);
                } else{
                    node.succStatements.add(node.nextStatement);
                }
            } else{
                if(node.nearestIfNextStatement != null){
                    node.succStatements.add(node.nearestIfNextStatement);
                } else{
                    node.succStatements.add(node.nearestCirculationStatement);
                }
            }
        }

//        类似于python在处理else节点
//        if(!statement.getElseStatements().isEmpty()){
        if(node.category.equals("While") || node.category.equals("For") || node.category.equals("Foreach")){
            if (node.nextStatement != null){
                node.succStatements.add(node.nextStatement);
            } else{
                node.succStatements.add(null);
            }
        }
        if(node.category.equals("If")){
            List<StatementInfo> subStatements = statement.getElseStatements();
            if(subStatements.isEmpty()){
                if( node.nearestIfNextStatement != null){
                    node.succStatements.add(node.nearestIfNextStatement);
                } else{
                    node.succStatements.add(node.nearestCirculationStatement);
                }
            } else{
                if(isContinue(subStatements.get(0)) || isBreak(subStatements.get(0))){
                    node.succStatements.add(node.nearestCirculationStatement);
                } else if (isExit(subStatements.get(0))) {
                    node.succStatements.add(null);
                } else{
                    node.succStatements.add(subStatements.get(0));
                }
            }
//        }
        }

        if(node.category.equals("Return")){
            node.succStatements = new ArrayList<>();
        }

        return node;
    }

    public static Map<String, Object> precessNode(Node root){
        List<StatementInfo>  statements = new ArrayList<>();
        if(root.statement instanceof MethodInfo){
            statements = ((MethodInfo)root.statement).getStatements();
        } else{
            statements = ((StatementInfo)root.statement).getStatements();
        }
        List<Map<String, Object>> maps = new ArrayList<>();
        Map<String, Object> map = new LinkedHashMap<>();
        if(statements.isEmpty()){
            ;
        } else{
            int length = statements.size();
            // 处理if中的语句
            for(int i = 0; i < length; i++){

                if(isExit(statements.get(i)) || isBreak(statements.get(i)) || isContinue(statements.get(i))){
                    break;
                }
                Node node = generateNode(i, root, ""); //得到当前节点的所有的信息
                Map<String, Object> precessedNode = precessNode(node); //递归的得到该语句内部的所有语句的信息
                maps.add(precessedNode);
            }
            if(root.statement instanceof StatementInfo){
                StatementInfo rootStatement = (StatementInfo) root.statement;
                if(!rootStatement.getElseStatements().isEmpty()){
                    // 处理else的语句
                    List<StatementInfo> elseStatements = rootStatement.getElseStatements();
                    int elseLength = elseStatements.size();
                    for(int i = 0; i < elseLength; i++){
                        Node node = generateNode(i, root, "else");
                        if(isExit(elseStatements.get(i)) || isBreak(elseStatements.get(i)) || isContinue(elseStatements.get(i))){
                            break;
                        }
                        Map<String, Object> precessedNode = precessNode(node);
                        maps.add(precessedNode);
                    }
                }
            }

        }

        map.put("Id", root.id);
        map.put("Text", root.text);
        map.put("Category", root.category);
        map.put("Lineno", root.lineno);
        List<StatementInfo> succStatements = root.succStatements;
        Set<Integer> sets = new HashSet<>();
        for(StatementInfo subStatement : succStatements){
            if(subStatement != null){
                sets.add((getText(subStatement) + subStatement.startLine).hashCode());
            }
        }
        map.put("SuccNodeId", sets);
        map.put("recursion", maps);
        return map;
    }
    public static void generateRoot(MethodInfo method, String filePath){

        Node node = new Node(method, -1, "ROOT!", "", -1);
        Map<String, Object> result = new HashMap<>();
        result = precessNode(node);
        String jsonPath = filePath.replace(".java", "_J!.json");
        writeJson(jsonPath, result, false);

    }

    static private List<File> getFiles(final File file) {
        final List<File> files = new ArrayList<File>();

        if (file.isFile() && file.getName().endsWith(".java")) {
            files.add(file);
        }

        else if (file.isDirectory()) {
            for (final File child : file.listFiles()) {
                final List<File> children = getFiles(child);
                files.addAll(children);
            }
        }

        return files;
    }
}