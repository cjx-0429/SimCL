import JavaParse.FileToJson;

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
        String codeDir = "/home/zhang/桌面/SimCL/Test/";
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
