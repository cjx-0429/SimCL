import data2C4_cs2py
import data2C4_java2cs
import data2C4_java2py
import removeComment

if __name__ == "__main__":
    dir_path = "/media/zhang/sysu/CodeSimilarity/Dataset/test/no_deleteourdata/traslation/"
    removeComment.remove_comments(dir_path)
    data2C4_java2py.walk_dir(dir_path)
    data2C4_cs2py.walk_dir(dir_path)
    data2C4_java2cs.walk_dir(dir_path)