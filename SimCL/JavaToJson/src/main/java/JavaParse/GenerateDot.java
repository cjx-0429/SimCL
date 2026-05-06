package JavaParse;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.TypeReference;

import java.awt.image.ImageProducer;
import java.io.*;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class GenerateDot {
    public static void main(String[] args) throws IOException {
        System.out.println(1 + " -> " + 2);
    }
    public static void generateDot(String jsonPath) throws IOException {
        List<Map<String, Object>> statements = null;
        try (BufferedReader br = new BufferedReader(new FileReader(jsonPath))) {
            String line;
            statements = new ArrayList<>();
            while ((line = br.readLine()) != null) {
                Map<String, Object> map = JSON.parseObject(line, new TypeReference<Map<String, Object>>() {
                });
                statements.add(map);
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        String dotPath = jsonPath.replace(".json",".dot");
        final BufferedWriter writer = new BufferedWriter(
                new FileWriter(dotPath));
        writer.write("digraph CFG{");
        writer.newLine();
        if (statements != null) {
            for (Map<String, Object> statement : statements) {
                try{
                    writeDot(writer, statement);
                }catch (NullPointerException e){
                    System.out.println("error path:" + jsonPath);
                    System.out.println("log:" + e);
                }

            }
        }
        writer.write("}");
        writer.close();

    }
    public static void writeDot(BufferedWriter writer, Map<String, Object> Map) throws IOException {
        List<Map<String, Object>> successors = (List<java.util.Map<String, Object>>) Map.get("recursion");
        int id = (int)Map.get("lineno");
        int returnNode = (int)Map.get("returnNodeId");
//        int preNodeId = (int)Map.get("preNodeId");
        List<Integer> succNodeId = (List<Integer>)Map.get("succNodeId");
//        boolean isLastNode = (boolean)Map.get("isLastNode");
//        String category = (String)Map.get("category");
        String text = (String)Map.get("text");
        writer.write(id + " " + "[" + "label=" + '"' +text + '"' + "]");
        writer.newLine();
        // 前驱节点不是-1,说明它不是第一个节点，则一定有前驱
        if(!succNodeId.isEmpty()){
            int succId = 0;
            for(int i = 0; i < succNodeId.size(); i++){
                succId = succNodeId.get(i);
                if( succId != -1) {
                    writer.write(id + " -> " + succId + ";");
                    writer.newLine();
                }
            }
        }
        // 一个for/while中最后一条语句,指向for/while节点
        if(returnNode != -1){
            writer.write(id + " -> " + returnNode + ";");
//            System.out.println("8888888888888");
            writer.newLine();
        }
        if(!successors.isEmpty()){
            for(Map<String, Object> successor : successors) {
                writeDot(writer, successor);
            }
        }
    }
}
