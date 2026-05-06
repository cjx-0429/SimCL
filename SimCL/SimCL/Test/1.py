
class Main:
    def __init__(self):
        self.list = [1, 2, 3, 4, 5]  # 示例数据
        self.index = 0
    
    def next(self):
        result = self.list[self.index]  # 获取当前值
        self.index += 1
        result = result * 2  # 增加的功能：将返回值乘以2  # 中文注释
        return result
