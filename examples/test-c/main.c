// C Test Project for LSP Testing
// 包含结构体、函数指针等用于测试 LSP 功能

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// 数据结构
typedef struct {
    int x;
    int y;
} Point;

typedef struct {
    char* data;
    size_t length;
    size_t capacity;
} StringBuffer;

// 函数声明
Point point_create(int x, int y);
void point_print(const Point* p);
Point point_add(const Point* a, const Point* b);

StringBuffer* sb_create(void);
void sb_append(StringBuffer* sb, const char* str);
void sb_print(const StringBuffer* sb);
void sb_free(StringBuffer* sb);

// 回调函数类型
typedef void (*Callback)(int value, void* user_data);

// 全局变量
static int callback_count = 0;

// 回调实现
void my_callback(int value, void* user_data) {
    callback_count++;
    printf("Callback #%d: value=%d, user_data=%s\n",
           callback_count, value, (const char*)user_data);
}

// 使用回调的函数
void process_with_callback(Callback cb, void* user_data) {
    for (int i = 0; i < 5; i++) {
        cb(i * 10, user_data);
    }
}

// Point 实现
Point point_create(int x, int y) {
    Point p = {x, y};
    return p;
}

void point_print(const Point* p) {
    printf("Point(%d, %d)\n", p->x, p->y);
}

Point point_add(const Point* a, const Point* b) {
    Point result = {a->x + b->x, a->y + b->y};
    return result;
}

// StringBuffer 实现
StringBuffer* sb_create(void) {
    StringBuffer* sb = (StringBuffer*)malloc(sizeof(StringBuffer));
    sb->capacity = 64;
    sb->length = 0;
    sb->data = (char*)malloc(sb->capacity);
    sb->data[0] = '\0';
    return sb;
}

void sb_append(StringBuffer* sb, const char* str) {
    size_t str_len = strlen(str);
    while (sb->length + str_len + 1 > sb->capacity) {
        sb->capacity *= 2;
        sb->data = (char*)realloc(sb->data, sb->capacity);
    }
    strcat(sb->data, str);
    sb->length += str_len;
}

void sb_print(const StringBuffer* sb) {
    printf("StringBuffer: %s\n", sb->data);
}

void sb_free(StringBuffer* sb) {
    if (sb) {
        free(sb->data);
        free(sb);
    }
}

// 枚举
enum Status {
    STATUS_OK = 0,
    STATUS_ERROR = 1,
    STATUS_PENDING = 2
};

// 联合体
union Data {
    int i;
    float f;
    char c;
};

// 递归函数
int factorial(int n) {
    if (n <= 1) return 1;
    return n * factorial(n - 1);
}

// 排序函数
void bubble_sort(int* arr, int n) {
    for (int i = 0; i < n - 1; i++) {
        for (int j = 0; j < n - i - 1; j++) {
            if (arr[j] > arr[j + 1]) {
                int temp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = temp;
            }
        }
    }
}

int main() {
    printf("=== C LSP Test Program ===\n\n");

    // 测试 Point
    Point p1 = point_create(10, 20);
    Point p2 = point_create(5, 15);
    Point p3 = point_add(&p1, &p2);
    printf("P1: "); point_print(&p1);
    printf("P2: "); point_print(&p2);
    printf("P1+P2: "); point_print(&p3);

    printf("\n");

    // 测试 StringBuffer
    StringBuffer* sb = sb_create();
    sb_append(sb, "Hello");
    sb_append(sb, " ");
    sb_append(sb, "World");
    sb_print(sb);
    sb_free(sb);

    printf("\n");

    // 测试回调
    process_with_callback(my_callback, "test");

    printf("\n");

    // 测试递归
    printf("factorial(5) = %d\n", factorial(5));

    printf("\n");

    // 测试排序
    int arr[] = {5, 2, 8, 1, 9, 3};
    int n = sizeof(arr) / sizeof(arr[0]);
    printf("Before sort: ");
    for (int i = 0; i < n; i++) printf("%d ", arr[i]);
    printf("\n");

    bubble_sort(arr, n);

    printf("After sort:  ");
    for (int i = 0; i < n; i++) printf("%d ", arr[i]);
    printf("\n");

    // 测试联合体
    union Data d;
    d.i = 65;
    printf("\nUnion: d.i = %d, d.c = %c\n", d.i, d.c);

    // 测试枚举
    enum Status status = STATUS_OK;
    printf("Status: %d\n", status);

    return 0;
}
