
using System;
using System.Collections.Generic;

public class Main {
    private List<int> list = new List<int> { 1, 2, 3, 4, 5 };  // 示例数据
    private int index = 0;

    public string Next() {
        int result = list[index];  // 获取当前值
        index++;
        result *= 2;  // 增加的功能：将返回值乘以2  // 中文注释
        return result.ToString();
    }
}
