import JavaParse.FileToJson;

import java.io.File;
import java.io.IOException;
import java.lang.reflect.Field;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

import JavaParse.GenerateDot;

public class Main {
    private static String codeDir;

    public static void main(String[] args) throws IOException {
        // 默认处理与 JavaToJson 同级的 Test 目录（即 SimCL/Test）；或传入第一个参数为绝对/相对路径
        String codeDir;
        if (args != null && args.length > 0) {
            codeDir = args[0];
            if (!codeDir.endsWith(File.separator)) {
                codeDir = codeDir + File.separator;
            }
        } else {
            codeDir = new File("../Test").getCanonicalPath() + File.separator;
        }
        long startTime = System.currentTimeMillis();
        // 将java源代码转换成json格式
        FileToJson.generateJson(codeDir);
        long endTime = System.currentTimeMillis();
        long totalTime = endTime - startTime;
        System.out.println("time:" + totalTime);
//         将python源代码转换成json格式

//        //获取所有生成的json文件
//        List<String> jsonPaths = new ArrayList<>();
//        Files.walk(Paths.get(codeDir))
//                .filter(Files::isRegularFile)
//                .filter(path -> path.toString().toLowerCase().endsWith(".json"))
//                .forEach(file -> jsonPaths.add(file.toString()));
//        //将json文件转换成dot文件
//        for(String jsonPath : jsonPaths){
////            String dotPath = jsonPath.replace(".json",".dot");
////            System.out.println("jsonPath" + jsonPath);
//            GenerateDot.generateDot(jsonPath);
//        }
    }
}
