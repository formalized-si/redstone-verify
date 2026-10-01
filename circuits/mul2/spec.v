module mul2(input a0, input a1, input b0, input b1, output p0, output p1, output p2, output p3);
  assign {p3, p2, p1, p0} = {a1, a0} * {b1, b0};
endmodule
